"""
# UI 声明式表单 / UI declarative forms

表单字段控件与 ui.form(...)：按表单名称、默认内容与形式生成统一表单；内置预设、自定义字段、错误行与按钮。
Form fields and ui.form(...): consistent forms from a name, defaults and a style; presets, custom
fields, error line and actions.

Author: Schear.kai
Email: schear.kai@gmail.com
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from .base import SafeHtml, esc, render_content
from .buttons import button
from .cards import card
from .icons import icon


def check(
    label: Any,
    *,
    checked: bool = False,
    id: str = "",
    name: str = "",
    value: str = "1",
    attrs: str = "",
    class_name: str = "",
) -> SafeHtml:
    """# 独立复选框（开关/指标/自动刷新；label 可带组件）。Standalone checkbox."""
    classes = ["check"]
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    checked_attr = " checked" if checked else ""
    id_attr = f' id="{esc(id)}"' if id else ""
    name_attr = f' name="{esc(name)}"' if name else ""
    extra = f" {attrs.strip()}" if attrs.strip() else ""
    return SafeHtml(
        f'<label class="{" ".join(classes)}"><input type="checkbox"{id_attr}{name_attr} '
        f'value="{esc(value)}"{checked_attr}{extra}><span>{render_content(label)}</span></label>'
    )


def field(
    label: str,
    control: str,
    *,
    for_id: str | None = None,
    hint: str = "",
    error: str = "",
    required: bool = False,
    class_name: str = "",
    wrapper_attrs: str = "",
    label_attrs: str = "",
    hint_attrs: str = "",
    error_attrs: str = "",
) -> str:
    """# 表单字段包装（label + 控件 + 提示/错误）。Form field wrapper."""
    classes = ["field"]
    if error:
        classes.append("has-error")
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    mark = '<span class="field-required" aria-hidden="true">*</span>' if required else ""
    for_attr = f' for="{esc(for_id)}"' if for_id else ""
    wrapper_extra = f" {wrapper_attrs.strip()}" if wrapper_attrs.strip() else ""
    label_extra = f" {label_attrs.strip()}" if label_attrs.strip() else ""
    hint_extra = f" {hint_attrs.strip()}" if hint_attrs.strip() else ""
    error_extra = f" {error_attrs.strip()}" if error_attrs.strip() else ""
    hint_html = f'<p class="field-hint"{hint_extra}>{esc(hint)}</p>' if hint or hint_extra else ""
    error_html = (
        f'<p class="field-error" role="alert"{error_extra}>{esc(error)}</p>'
        if error or error_extra
        else ""
    )
    return SafeHtml(
        f'<div class="{" ".join(classes)}"{wrapper_extra}>'
        f'<label class="field-label"{for_attr}{label_extra}>{esc(label)}{mark}</label>'
        f"{control}{hint_html}{error_html}</div>"
    )


def input(
    *,
    id: str = "",
    name: str = "",
    type: str = "text",
    value: Any = "",
    placeholder: str = "",
    attrs: str = "",
    class_name: str = "",
) -> str:
    """# 输入框 / Input element."""
    classes = ["input"]
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    extra = f" {attrs.strip()}" if attrs.strip() else ""
    return SafeHtml(
        f'<input class="{" ".join(classes)}" id="{esc(id)}" name="{esc(name)}" '
        f'type="{esc(type)}" value="{esc(value)}" placeholder="{esc(placeholder)}"{extra}>'
    )


def textarea(
    *,
    id: str = "",
    name: str = "",
    value: str = "",
    placeholder: str = "",
    attrs: str = "",
    class_name: str = "",
) -> str:
    """# 多行文本框 / Textarea element."""
    classes = ["input", "textarea"]
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    extra = f" {attrs.strip()}" if attrs.strip() else ""
    return SafeHtml(
        f'<textarea class="{" ".join(classes)}" id="{esc(id)}" name="{esc(name)}" '
        f'placeholder="{esc(placeholder)}"{extra}>{esc(value)}</textarea>'
    )


def select(
    *,
    id: str = "",
    name: str = "",
    options: Iterable[tuple[str, str]],
    selected: str | None = None,
    attrs: str = "",
    class_name: str = "",
) -> str:
    """# 选择框 / Select element."""
    rows = []
    for value, label in options:
        sel = " selected" if selected is not None and str(value) == str(selected) else ""
        rows.append(f'<option value="{esc(value)}"{sel}>{esc(label)}</option>')
    classes = ["input", "select"]
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    extra = f" {attrs.strip()}" if attrs.strip() else ""
    return SafeHtml(
        f'<select class="{" ".join(classes)}" id="{esc(id)}" name="{esc(name)}"{extra}>'
        + "".join(rows)
        + "</select>"
    )


# -- 声明式表单构建 ------------------------------------------------------

FORM_STYLES: tuple[str, ...] = ("stack", "grid", "inline", "auth")
_UNSET = object()

FORM_PRESETS: dict[str, dict[str, Any]] = {
    "login": {
        "style": "auth",
        "card": False,
        "data": {"data-auth-form": "", "data-mode": "login"},
        "fields": [
            {
                "name": "username",
                "label": "用户名",
                "id": "auth-username",
                "placeholder": "用户名（默认 admin）",
                "autocomplete": "username",
                "maxlength": 64,
                "required": True,
            },
            {
                "name": "password",
                "label": "密码",
                "type": "password",
                "id": "auth-password",
                "placeholder": "输入密码",
                "autocomplete": "current-password",
                "required": True,
                "toggle": True,
            },
        ],
        "error": {"id": "auth-error"},
        "submit": {"label": "登录", "icon_name": "login", "size": "lg", "class_name": "w-full"},
    },
    "profile": {
        "title": "我的资料",
        "subtitle": "用户名与权限不可自行修改；邮箱、手机号选填且可自行更新",
        "style": "grid",
        "data": {"data-profile-form": ""},
        "fields": [
            {
                "name": "email",
                "label": "邮箱（选填）",
                "type": "email",
                "id": "account-email",
                "placeholder": "name@example.com",
                "autocomplete": "email",
                "maxlength": 254,
                "hint": "留空表示不填写。",
            },
            {
                "name": "phone",
                "label": "手机号（选填）",
                "type": "tel",
                "id": "account-phone",
                "placeholder": "如 13800138000",
                "autocomplete": "tel",
                "maxlength": 32,
                "hint": "支持数字、+、-、括号与空格。",
            },
        ],
        "error": True,
        "submit": {"label": "保存资料", "icon_name": "save"},
    },
    "password": {
        "title": "修改密码",
        "subtitle": "修改密码需要验证当前密码；保存后其它会话会被撤销，当前会话轮换",
        "style": "stack",
        "data": {"data-account-form": ""},
        "fields": [
            {
                "name": "old",
                "label": "当前密码",
                "type": "password",
                "id": "account-old",
                "placeholder": "输入当前密码",
                "autocomplete": "current-password",
                "hint": "修改密码需要先验证当前密码。",
                "required": True,
                "toggle": True,
            },
            {
                "name": "new",
                "label": "新密码",
                "type": "password",
                "id": "account-new",
                "placeholder": "至少 8 位",
                "autocomplete": "new-password",
                "hint": "新密码至少 8 位；保存后其它会话会被撤销，当前会话轮换。",
                "minlength": 8,
                "required": True,
                "toggle": True,
            },
            {
                "name": "confirm",
                "label": "确认新密码",
                "type": "password",
                "id": "account-confirm",
                "placeholder": "再次输入新密码",
                "autocomplete": "new-password",
                "minlength": 8,
                "required": True,
                "toggle": True,
            },
        ],
        "error": {"id": "account-error"},
        "submit": {"label": "更新密码", "icon_name": "key"},
    },
    "user-add": {
        "title": "添加用户",
        "subtitle": "创建后用户可立即登录；密码至少 8 位，邮箱与手机号选填",
        "style": "grid",
        "data": {"data-user-add-form": ""},
        "defaults": {"role": "user"},
        "fields": [
            {
                "name": "username",
                "label": "用户名",
                "id": "user-add-username",
                "placeholder": "唯一用户名",
                "autocomplete": "off",
                "maxlength": 64,
                "required": True,
            },
            {
                "name": "password",
                "label": "初始密码",
                "type": "password",
                "id": "user-add-password",
                "placeholder": "至少 8 位",
                "autocomplete": "new-password",
                "hint": "新用户首次登录后应自行修改。",
                "minlength": 8,
                "required": True,
                "toggle": True,
            },
            {
                "name": "role",
                "label": "权限",
                "type": "select",
                "id": "user-add-role",
                "options": [
                    ("system", "系统管理员"),
                    ("admin", "管理员"),
                    ("developer", "开发者"),
                    ("user", "用户"),
                ],
                "hint": (
                    "system 用户最多 5 个（含内置 admin）；仅默认 admin 可创建/删除 system 用户；"
                    "实际可选权限由服务端按当前账号校验"
                ),
                "required": True,
            },
            {
                "name": "email",
                "label": "邮箱（选填）",
                "type": "email",
                "id": "user-add-email",
                "placeholder": "name@example.com",
                "autocomplete": "off",
                "maxlength": 254,
            },
            {
                "name": "phone",
                "label": "手机号（选填）",
                "type": "tel",
                "id": "user-add-phone",
                "placeholder": "如 13800138000",
                "autocomplete": "off",
                "maxlength": 32,
            },
        ],
        "error": True,
        "submit": {"label": "添加用户", "icon_name": "user-plus"},
    },
    "user-reset": {
        "title": "重置用户密码",
        "subtitle": "无需旧密码；表单目标已按当前权限过滤",
        "style": "stack",
        "data": {"data-user-password-form": ""},
        "fields": [
            {
                "name": "username",
                "label": "目标用户",
                "type": "select",
                "id": "user-reset-user",
                "options": [],
                "placeholder": "请选择用户",
                "hint": "重置后该用户所有会话失效，需用新密码重新登录。",
                "required": True,
            },
            {
                "name": "new_password",
                "label": "新密码",
                "type": "password",
                "id": "user-reset-password",
                "placeholder": "至少 8 位",
                "autocomplete": "new-password",
                "minlength": 8,
                "required": True,
                "toggle": True,
            },
            {
                "name": "confirm",
                "label": "确认新密码",
                "type": "password",
                "id": "user-reset-confirm",
                "placeholder": "再次输入新密码",
                "autocomplete": "new-password",
                "minlength": 8,
                "required": True,
                "toggle": True,
            },
        ],
        "error": True,
        "submit": {"label": "重置密码", "icon_name": "key"},
    },
}


def form_presets() -> list[str]:
    """# 列出内置表单预设名。List built-in form preset names."""
    return sorted(FORM_PRESETS)


def _slug(value: Any) -> str:
    """# 生成安全 slug（内部）。Build a safe slug (internal)."""
    text = re.sub(r"[^a-z0-9_-]+", "-", str(value or "").strip().lower()).strip("-")
    return text or "form"


def _option_pairs(options: Any) -> list[tuple[str, str]]:
    """# 归一化选项（Mapping 或二元组序列）（内部）。Normalise options (internal)."""
    if isinstance(options, Mapping):
        return [(str(key), str(value)) for key, value in options.items()]
    pairs: list[tuple[str, str]] = []
    for item in options or ():
        if isinstance(item, (tuple, list)) and len(item) >= 2:
            pairs.append((str(item[0]), str(item[1])))
        else:
            pairs.append((str(item), str(item)))
    return pairs


def _checkbox_control(field: Mapping[str, Any], field_id: str, name: str, value: Any) -> str:
    """# 复选框控件（内部）。Checkbox control (internal)."""
    checked = " checked" if bool(value) or bool(field.get("checked")) else ""
    disabled = " disabled" if field.get("disabled") else ""
    text = str(field.get("text") or field.get("label") or name)
    extra = f" {field['attrs'].strip()}" if str(field.get("attrs") or "").strip() else ""
    check_class = str(field.get("check_class") or "check")
    return (
        f'<label class="{esc(check_class)}"><input type="checkbox" id="{esc(field_id)}" '
        f'name="{esc(name)}" value="{esc(field.get("value", "1"))}"{checked}{disabled}{extra}>'
        f"<span>{esc(text)}</span></label>"
    )


def _control(field: Mapping[str, Any], *, field_id: str, name: str, value: Any) -> str:
    """# 生成单个控件 HTML（内部）。Render one field control (internal)."""
    kind = str(field.get("type") or "text").strip().lower()
    attrs_bit = str(field.get("attrs") or "").strip()
    extra = f" {attrs_bit}" if attrs_bit else ""
    classes = ["input"]
    if field.get("mono"):
        classes.append("mono")
    if field.get("class_name"):
        classes.extend(str(field["class_name"]).split())
    class_attr = " ".join(classes)
    required = " required" if field.get("required") else ""
    disabled = " disabled" if field.get("disabled") else ""
    readonly = " readonly" if field.get("readonly") else ""
    placeholder = (
        f' placeholder="{esc(field.get("placeholder", ""))}"' if field.get("placeholder") else ""
    )
    if kind == "checkbox":
        return _checkbox_control(field, field_id, name, value)
    if kind == "hidden":
        return (
            f'<input type="hidden" id="{esc(field_id)}" name="{esc(name)}" '
            f'value="{esc(value)}"{extra}>'
        )
    if kind == "custom":
        return str(field.get("html") or "")
    if kind == "textarea":
        classes.append("textarea")
        class_attr = " ".join(classes)
        rows = f' rows="{int(field.get("rows") or 4)}"' if field.get("rows") is not None else ""
        maxlength = (
            f' maxlength="{int(field["maxlength"])}"' if field.get("maxlength") is not None else ""
        )
        return (
            f'<textarea class="{class_attr}" id="{esc(field_id)}" name="{esc(name)}"'
            f"{placeholder}{rows}{maxlength}{required}{disabled}{readonly}{extra}>"
            f"{esc(value)}</textarea>"
        )
    if kind == "select":
        options = _option_pairs(field.get("options"))
        placeholder_opt = ""
        current = "" if value is None else str(value)
        if field.get("placeholder") is not None:
            selected = " selected" if current == "" else ""
            placeholder_opt = f'<option value=""{selected}>{esc(field.get("placeholder"))}</option>'
        rows = []
        for option_value, option_label in options:
            selected = " selected" if option_value == current else ""
            rows.append(
                f'<option value="{esc(option_value)}"{selected}>{esc(option_label)}</option>'
            )
        return (
            f'<select class="{class_attr} select" id="{esc(field_id)}" name="{esc(name)}"'
            f"{required}{disabled}{extra}>{placeholder_opt}{''.join(rows)}</select>"
        )
    input_types = {
        "text",
        "email",
        "tel",
        "password",
        "number",
        "search",
        "url",
        "date",
        "time",
        "color",
    }
    input_type = kind if kind in input_types else "text"
    safe_value = "" if input_type == "password" else esc(value)
    bits = [
        f'class="{class_attr}"',
        f'id="{esc(field_id)}"',
        f'name="{esc(name)}"',
        f'type="{input_type}"',
        f'value="{safe_value}"',
    ]
    if placeholder:
        bits.append(placeholder.strip())
    for key in (
        "autocomplete",
        "minlength",
        "maxlength",
        "min",
        "max",
        "step",
        "pattern",
        "inputmode",
    ):
        if field.get(key) is not None:
            bits.append(f'{key}="{esc(field[key])}"')
    control = "<input " + " ".join(bits) + required + disabled + readonly + extra + ">"
    if input_type == "password" and field.get("toggle", True):
        control = (
            '<div class="password-wrap">'
            + control
            + f'<button class="password-toggle" type="button" '
            f'data-password-toggle="#{esc(field_id)}" aria-label="显示密码" '
            'aria-pressed="false">' + icon("eye") + "</button></div>"
        )
    return control


def _render_field(
    form_slug: str, field_spec: Mapping[str, Any], defaults: Mapping[str, Any]
) -> str:
    """# 渲染单个字段（含 label/hint/error/span）（内部）。Render one field (internal)."""
    kind = str(field_spec.get("type") or "text").strip().lower()
    name = str(field_spec.get("name") or "").strip()
    field_id = str(field_spec.get("id") or f"{form_slug}-{_slug(name)}")
    if kind == "hidden":
        raw_value = defaults.get(name, field_spec.get("value", ""))
        return _control(field_spec, field_id=field_id, name=name, value=raw_value)
    if kind == "custom" and field_spec.get("raw"):
        return str(field_spec.get("html") or "")
    value = defaults.get(name, field_spec.get("value", ""))
    label = str(field_spec.get("label") or "")
    hint = str(field_spec.get("hint") or "")
    error = str(field_spec.get("error") or "")
    required = bool(field_spec.get("required"))
    class_name = str(field_spec.get("class_name") or "")
    wrapper_attrs = str(field_spec.get("wrapper_attrs") or "")
    label_attrs = str(field_spec.get("label_attrs") or "")
    hint_attrs = str(field_spec.get("hint_attrs") or "")
    error_attrs = str(field_spec.get("error_attrs") or "")
    if field_spec.get("span"):
        class_name = (class_name + f" span-{field_spec['span']}").strip()
    wrapper_extra = f" {wrapper_attrs.strip()}" if wrapper_attrs.strip() else ""
    hint_extra = f" {hint_attrs.strip()}" if hint_attrs.strip() else ""
    error_extra = f" {error_attrs.strip()}" if error_attrs.strip() else ""
    if kind == "checkbox":
        hint_html = (
            f'<p class="field-hint"{hint_extra}>{esc(hint)}</p>' if hint or hint_extra else ""
        )
        error_html = (
            f'<p class="field-error" role="alert"{error_extra}>{esc(error)}</p>'
            if error or error_extra
            else ""
        )
        control = _checkbox_control(field_spec, field_id, name, value)
        if field_spec.get("bare"):
            return control + hint_html + error_html
        classes = " ".join(part for part in ("field", class_name) if part)
        return f'<div class="{classes}"{wrapper_extra}>{control}{hint_html}{error_html}</div>'
    control = _control(field_spec, field_id=field_id, name=name, value=value)
    if field_spec.get("bare"):
        hint_html = (
            f'<p class="field-hint"{hint_extra}>{esc(hint)}</p>' if hint or hint_extra else ""
        )
        error_html = (
            f'<p class="field-error" role="alert"{error_extra}>{esc(error)}</p>'
            if error or error_extra
            else ""
        )
        return control + hint_html + error_html
    target_for = str(field_spec.get("for_id") or ("" if kind == "custom" else field_id))
    return field(
        label,
        control,
        for_id=target_for or None,
        hint=hint,
        error=error,
        required=required,
        class_name=class_name,
        wrapper_attrs=wrapper_attrs,
        label_attrs=label_attrs,
        hint_attrs=hint_attrs,
        error_attrs=error_attrs,
    )


def _form_data(slug: str, preset: Mapping[str, Any], data: Mapping[str, Any] | None) -> str:
    """# 渲染 data-* 属性（自动 data-<slug>-form + 预设/调用合并）（内部）。Render data attrs."""
    merged: dict[str, Any] = {}
    for key, value in (preset.get("data") or {}).items():
        merged[str(key)] = value
    if data:
        for key, value in data.items():
            merged[str(key)] = value
    if not merged:
        merged[f"data-{slug}-form"] = ""
    parts: list[str] = []
    for key, value in merged.items():
        clean = str(key).strip()
        if not clean or any(ch.isspace() for ch in clean):
            continue
        if value in ("", True, None):
            parts.append(f" {clean}")
        else:
            parts.append(f' {clean}="{esc(value)}"')
    return "".join(parts)


def _submit_html(submit: Any) -> str:
    """# 生成提交按钮（内部）。Render the submit button (internal)."""
    if submit is False or submit is None:
        return ""
    spec: dict[str, Any] = dict(submit) if isinstance(submit, Mapping) else {"label": str(submit)}
    label = str(spec.pop("label", "提交"))
    attrs = str(spec.pop("attrs", "") or "")
    if "type=" not in attrs:
        attrs = ('type="submit" ' + attrs).strip()
    return button(
        label,
        variant=str(spec.pop("variant", "primary")),
        size=str(spec.pop("size", "md")),
        icon_name=spec.pop("icon_name", None),
        attrs=attrs,
        class_name=str(spec.pop("class_name", "")),
    )


def _error_html(error: Any) -> str:
    """# 生成表单错误行（内部）。Render the form error line (internal)."""
    if error in (False, None):
        return ""
    error_id = ""
    attrs = ""
    if isinstance(error, Mapping):
        error_id = f' id="{esc(error["id"])}"' if error.get("id") else ""
        attrs = f" {str(error.get('attrs')).strip()}" if error.get("attrs") else ""
    return f'<p class="auth-error"{error_id} role="alert" data-form-error hidden{attrs}></p>'


# 保存组件引用，避免 form(card=...) 参数遮蔽模块级 card()。
_card_component = card


def form(
    name: str,
    defaults: Mapping[str, Any] | None = None,
    style: str | None = None,
    *,
    values: Mapping[str, Any] | None = None,
    fields: Sequence[Mapping[str, Any]] | None = None,
    overrides: Mapping[str, Mapping[str, Any]] | None = None,
    title: str | None = None,
    subtitle: str | None = None,
    submit: Any = _UNSET,
    actions: str = "",
    actions_class: str = "form-actions",
    submit_last: bool = False,
    before: str = "",
    after: str = "",
    body_class: str = "",
    error: Any = _UNSET,
    data: Mapping[str, Any] | None = None,
    attrs: str = "",
    class_name: str = "",
    novalidate: bool = True,
    card: bool | None = None,
    form_id: str | None = None,
) -> str:
    """
    # 声明式表单构建 / Declarative form builder

    只需提供表单名称、默认内容与表单形式即可生成一致的表单 HTML；字段默认取内置预设（login/profile/
    password/user-add/user-reset），也可以用 fields 自定义字段，或通过 overrides 局部覆盖预设字段。
    Build consistent form HTML from a form name, default values and a style. Fields default to a
    built-in preset; pass fields for custom fields or overrides to tweak preset fields.

    ## Args
    ```
    name (str): # 表单名称；预设名或自定义 slug。Form name/preset key or custom slug.
    defaults (Mapping | None): # 默认内容/默认值。Default values.
    style (str | None): # 表单形式：stack/grid/inline/auth；默认取预设或 stack。Form style.
    values (Mapping | None): # defaults 的别名（合并）。Alias merged into defaults.
    fields (Sequence[Mapping] | None): # 自定义字段（给出则忽略预设字段）。Custom fields.
    overrides (Mapping[str, Mapping] | None): # 按 name 局部覆盖字段属性。Per-field overrides.
    title (str | None): # 卡片标题；与 subtitle 一起决定是否包 card。Card title.
    subtitle (str | None): # 卡片副标题。Card subtitle.
    submit (Any): # 提交按钮文字/配置；False 不渲染。Submit label/config; False disables.
    actions (str): # 追加到动作区的受信任 HTML（如目标/状态/取消按钮）。Extra trusted actions HTML.
    actions_class (str): # 动作区 class；"" 不包 wrapper（如 modal-foot/comm-actions）。
        # Actions wrapper class; empty emits raw.
    submit_last (bool): # 提交按钮排在 actions 之后（弹窗取消→保存）。Place submit after actions.
    before (str): # 表单内、字段前的受信任 HTML（如 modal-head）。Trusted HTML before fields (e.g. modal head).
    after (str): # 表单内、动作区后的受信任 HTML（如说明/备注）。Trusted HTML after actions (e.g. note).
    body_class (str): # 字段+错误行包裹层 class（如 modal-body）。
        # Wrapper class for fields+error (e.g. modal-body).
    error (Any): # 是否渲染错误行；可传 {id, attrs}。Whether/how to render the error line.
    data (Mapping | None): # data-* 属性；与预设合并。data-* attributes merged with preset.
    attrs (str): # 原始表单属性（action/method 等）。Raw trusted form attributes.
    class_name (str): # 追加到表单的 class。Extra form classes.
    novalidate (bool): # 是否输出 novalidate。Whether to output novalidate.
    card (bool | None): # 是否包 ui.card；None 按 title/subtitle/预设决定。Wrap in card.
    form_id (str | None): # 表单 id（可选）。Optional form id.
    ```

    ## Returns
    ```
    str: # 表单（或卡片包表单）HTML。Form (or card-wrapped form) HTML.
    ```

    ## Examples
    ```
    ui.form("profile", {"email": "a@example.com"}, "grid")
    ui.form("login", {"username": "admin"}, data={"data-next": "/"})
    ui.form("feedback", {"kind": "bug"}, "grid", title="反馈", fields=[
        {"name": "kind", "label": "类型", "type": "select", "options": [("bug", "问题")]},
        {"name": "content", "label": "内容", "type": "textarea", "required": True},
    ])
    ```
    """
    if not isinstance(name, str) or not name.strip():
        name = "form"
    name = name.strip()
    preset = dict(FORM_PRESETS.get(name, {})) if fields is None else {}
    slug = _slug(name)
    if fields is not None:
        raw_fields: list[dict[str, Any]] = [dict(item) for item in fields]
    else:
        raw_fields = [dict(item) for item in preset.get("fields", ())]
    if overrides:
        for index, field_spec in enumerate(raw_fields):
            field_name = str(field_spec.get("name") or "")
            patch = overrides.get(field_name)
            if patch:
                raw_fields[index] = {**field_spec, **dict(patch)}
    merged_defaults: dict[str, Any] = dict(preset.get("defaults") or {})
    if defaults:
        merged_defaults.update(dict(defaults))
    if values:
        merged_defaults.update(dict(values))
    chosen_style = str(style or preset.get("style") or "stack").strip().lower()
    if chosen_style not in FORM_STYLES:
        chosen_style = "stack"
    resolved_title = title if title is not None else preset.get("title")
    resolved_subtitle = subtitle if subtitle is not None else preset.get("subtitle")
    resolved_error = preset.get("error", True) if error is _UNSET else error
    resolved_submit = preset.get("submit", "提交") if submit is _UNSET else submit
    classes = ["form"]
    if chosen_style == "inline":
        classes.append("form-inline")
    if class_name:
        classes.extend(part for part in class_name.split() if part)
    attrs_bits = [f'class="{" ".join(classes)}"']
    if form_id:
        attrs_bits.append(f'id="{esc(form_id)}"')
    attrs_bits.append(_form_data(slug, preset, data).strip())
    if novalidate:
        attrs_bits.append("novalidate")
    if attrs.strip():
        attrs_bits.append(attrs.strip())
    body_fields = "".join(
        _render_field(slug, field_spec, merged_defaults) for field_spec in raw_fields
    )
    if chosen_style == "grid":
        visible = "".join(
            _render_field(slug, field_spec, merged_defaults)
            for field_spec in raw_fields
            if str(field_spec.get("type") or "text").strip().lower() != "hidden"
        )
        hidden = "".join(
            _render_field(slug, field_spec, merged_defaults)
            for field_spec in raw_fields
            if str(field_spec.get("type") or "text").strip().lower() == "hidden"
        )
        body_fields = hidden + f'<div class="form-grid">{visible}</div>'
    submit_html = _submit_html(resolved_submit)
    if submit_last:
        actions_parts = ([actions] if actions else []) + ([submit_html] if submit_html else [])
    else:
        actions_parts = ([submit_html] if submit_html else []) + ([actions] if actions else [])
    actions_html = ""
    if actions_parts:
        joined = "".join(actions_parts)
        if actions_class.strip():
            actions_html = f'<div class="{esc(actions_class.strip())}">{joined}</div>'
        else:
            actions_html = joined
    inner_html = body_fields + _error_html(resolved_error)
    if body_class.strip():
        inner_html = f'<div class="{esc(body_class.strip())}">{inner_html}</div>'
    form_html = (
        "<form "
        + " ".join(part for part in attrs_bits if part)
        + ">"
        + before
        + inner_html
        + actions_html
        + after
        + "</form>"
    )
    wrap_card = card
    if wrap_card is None:
        wrap_card = bool(resolved_title or resolved_subtitle) or bool(preset.get("card"))
    if wrap_card:
        return SafeHtml(
            _card_component(form_html, title=resolved_title, subtitle=resolved_subtitle)
        )
    return SafeHtml(form_html)
