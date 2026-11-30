"""Add a screen (config flow) and change it later (options flow). One config entry per screen."""
from __future__ import annotations

import json
import secrets
from typing import Any

import voluptuous as vol

from homeassistant.components import webhook
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.network import NoURLAvailableError, get_url
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
)
from homeassistant.util import slugify

from . import layout as layout_mod
from . import schedule
from .const import (
    CONF_CRISP,
    CONF_DEBOUNCE_S,
    CONF_FORMAT,
    CONF_GREYS,
    CONF_HEIGHT,
    CONF_JPEG_QUALITY,
    CONF_LAYOUT,
    CONF_LOCAL_ONLY,
    CONF_NAME,
    CONF_OVERDUE_GRACE_S,
    CONF_REFRESH_MIN_S,
    CONF_RENDER_ON_CHANGE,
    CONF_ROTATE,
    CONF_SCHEDULE,
    CONF_TOKEN,
    CONF_WEBHOOK_ID,
    CONF_WIDTH,
    DEFAULTS,
    DOMAIN,
    FORMATS,
    GREY_CHOICES,
    IMAGE_URL,
    MAX_SIDE,
    ROTATIONS,
    WEBHOOK_URL,
)

CONF_LAYOUT_JSON = "layout_json"
CONF_USE_EXAMPLE = "use_example"
CONF_NEW_TOKEN = "new_device_token"
CONF_NEW_WEBHOOK = "new_webhook_id"


def _select(options, key: str) -> SelectSelector:
    return SelectSelector(SelectSelectorConfig(options=list(options), translation_key=key,
                                               mode=SelectSelectorMode.DROPDOWN))


def _number(lo: int, hi: int, step: int = 1, unit: str | None = None) -> NumberSelector:
    # unit_of_measurement must be left out, not None: HA rejects None, and the whole form fails with
    # a bare "400: Bad Request" (seen 2026-11-29 on "Picture and timing", which has JPEG quality with no unit).
    config = NumberSelectorConfig(min=lo, max=hi, step=step, mode=NumberSelectorMode.BOX)
    if unit:
        config["unit_of_measurement"] = unit
    return NumberSelector(config)


def _size_ok(width: int, height: int) -> bool:
    return 0 < width <= MAX_SIDE and 0 < height <= MAX_SIDE


def _urls(hass: HomeAssistant, data: dict, options: dict) -> dict[str, str]:
    """Full URLs for the X4 build config. Uses HA's internal (home network) URL when one is set."""
    try:
        base = get_url(hass, allow_external=False, allow_cloud=False, prefer_external=False)
    except NoURLAvailableError:
        base = "http://<home-assistant-address>:8123"
    ext = "jpg" if options.get(CONF_FORMAT) == "jpeg" else "png"
    return {
        "image_url": base + IMAGE_URL.format(device_token=data[CONF_TOKEN], ext=ext),
        "webhook_url": base + WEBHOOK_URL.format(webhook_id=data[CONF_WEBHOOK_ID]),
    }


class CivicDisplayConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        problem = ""
        if user_input is not None:
            name = user_input[CONF_NAME].strip()
            await self.async_set_unique_id(slugify(name) or "screen")
            self._abort_if_unique_id_configured()
            width, height = int(user_input[CONF_WIDTH]), int(user_input[CONF_HEIGHT])
            text = (user_input.get(CONF_LAYOUT_JSON) or "").strip()
            layout = None
            try:
                layout = layout_mod.parse(text) if text else await self.hass.async_add_executor_job(layout_mod.example)
            except layout_mod.LayoutError as err:
                errors[CONF_LAYOUT_JSON] = "invalid_layout"
                problem = str(err)
            if not name:
                errors[CONF_NAME] = "name_required"
            if not _size_ok(width, height):
                errors["base"] = "too_big"
            if not errors:
                data = {CONF_NAME: name, CONF_TOKEN: secrets.token_urlsafe(32), CONF_WEBHOOK_ID: webhook.async_generate_id()}
                options = {**DEFAULTS, CONF_WIDTH: width, CONF_HEIGHT: height,
                           CONF_ROTATE: user_input[CONF_ROTATE], CONF_FORMAT: user_input[CONF_FORMAT], CONF_LAYOUT: layout}
                return self.async_create_entry(title=name, data=data, options=options,
                                               description_placeholders=_urls(self.hass, data, options))
        schema = vol.Schema({
            vol.Required(CONF_NAME, default=(user_input or {}).get(CONF_NAME, "")): str,
            vol.Required(CONF_WIDTH, default=DEFAULTS[CONF_WIDTH]): _number(100, MAX_SIDE, unit="px"),
            vol.Required(CONF_HEIGHT, default=DEFAULTS[CONF_HEIGHT]): _number(100, MAX_SIDE, unit="px"),
            vol.Required(CONF_ROTATE, default=DEFAULTS[CONF_ROTATE]): _select(ROTATIONS, "rotate"),
            vol.Required(CONF_FORMAT, default=DEFAULTS[CONF_FORMAT]): _select(FORMATS, "format"),
            vol.Optional(CONF_LAYOUT_JSON, default=(user_input or {}).get(CONF_LAYOUT_JSON, "")):
                TextSelector(TextSelectorConfig(multiline=True)),
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors,
                                    description_placeholders={"problem": problem})

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return CivicDisplayOptionsFlow()


class CivicDisplayOptionsFlow(OptionsFlow):
    """Menu: settings · layout · show the X4's URLs · make new secrets."""

    @property
    def _options(self) -> dict:
        return {**DEFAULTS, **self.config_entry.options}

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="init", menu_options=["settings", "layout", "urls", "rotate"])

    async def async_step_settings(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        opts = self._options
        errors: dict[str, str] = {}
        problem = ""
        if user_input is not None:
            new = {**opts, **user_input}
            for k in (CONF_WIDTH, CONF_HEIGHT, CONF_JPEG_QUALITY, CONF_REFRESH_MIN_S, CONF_DEBOUNCE_S, CONF_OVERDUE_GRACE_S):
                new[k] = int(new[k])
            try:
                new[CONF_SCHEDULE] = schedule.format_schedule(schedule.parse(new[CONF_SCHEDULE]))
            except schedule.ScheduleError as err:
                errors[CONF_SCHEDULE] = "invalid_schedule"
                problem = str(err)
            if not _size_ok(new[CONF_WIDTH], new[CONF_HEIGHT]):
                errors["base"] = "too_big"
            if not errors:
                return self.async_create_entry(data=new)
        schema = vol.Schema({
            vol.Required(CONF_FORMAT, default=opts[CONF_FORMAT]): _select(FORMATS, "format"),
            vol.Required(CONF_GREYS, default=str(opts[CONF_GREYS])): _select(GREY_CHOICES, "greys"),
            vol.Required(CONF_CRISP, default=opts[CONF_CRISP]): BooleanSelector(),
            vol.Required(CONF_JPEG_QUALITY, default=opts[CONF_JPEG_QUALITY]): _number(10, 95),
            vol.Required(CONF_ROTATE, default=opts[CONF_ROTATE]): _select(ROTATIONS, "rotate"),
            vol.Required(CONF_WIDTH, default=opts[CONF_WIDTH]): _number(100, MAX_SIDE, unit="px"),
            vol.Required(CONF_HEIGHT, default=opts[CONF_HEIGHT]): _number(100, MAX_SIDE, unit="px"),
            vol.Required(CONF_REFRESH_MIN_S, default=opts[CONF_REFRESH_MIN_S]): _number(30, 3600, unit="s"),
            vol.Required(CONF_RENDER_ON_CHANGE, default=opts[CONF_RENDER_ON_CHANGE]): BooleanSelector(),
            vol.Required(CONF_DEBOUNCE_S, default=opts[CONF_DEBOUNCE_S]): _number(0, 300, unit="s"),
            vol.Required(CONF_LOCAL_ONLY, default=opts[CONF_LOCAL_ONLY]): BooleanSelector(),
            vol.Required(CONF_SCHEDULE, default=opts[CONF_SCHEDULE]): TextSelector(TextSelectorConfig(multiline=True)),
            vol.Required(CONF_OVERDUE_GRACE_S, default=opts[CONF_OVERDUE_GRACE_S]): _number(0, 3600, unit="s"),
        })
        return self.async_show_form(step_id="settings", data_schema=schema, errors=errors,
                                    description_placeholders={"problem": problem})

    async def async_step_layout(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        opts = self._options
        errors: dict[str, str] = {}
        problem = ""
        if user_input is not None:
            try:
                if user_input.get(CONF_USE_EXAMPLE):
                    layout = await self.hass.async_add_executor_job(layout_mod.example)
                else:
                    layout = layout_mod.parse(user_input.get(CONF_LAYOUT_JSON) or "")
            except layout_mod.LayoutError as err:
                errors[CONF_LAYOUT_JSON] = "invalid_layout"
                problem = str(err)
            if not errors:
                return self.async_create_entry(data={**opts, CONF_LAYOUT: layout})
        current = opts.get(CONF_LAYOUT) or await self.hass.async_add_executor_job(layout_mod.example)
        schema = vol.Schema({
            vol.Optional(CONF_LAYOUT_JSON, default=json.dumps(current, indent=2, ensure_ascii=False)):
                TextSelector(TextSelectorConfig(multiline=True)),
            vol.Optional(CONF_USE_EXAMPLE, default=False): BooleanSelector(),
        })
        return self.async_show_form(step_id="layout", data_schema=schema, errors=errors,
                                    description_placeholders={"problem": problem})

    async def async_step_urls(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_abort(reason="urls", description_placeholders=_urls(
            self.hass, dict(self.config_entry.data), self._options))

    async def async_step_rotate(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            data = dict(self.config_entry.data)
            if user_input.get(CONF_NEW_TOKEN):
                data[CONF_TOKEN] = secrets.token_urlsafe(32)
            if user_input.get(CONF_NEW_WEBHOOK):
                data[CONF_WEBHOOK_ID] = webhook.async_generate_id()
            if data == dict(self.config_entry.data):
                return self.async_abort(reason="nothing_changed")
            # the update listener reloads the screen with the new secrets; the old URL stops working at once
            self.hass.config_entries.async_update_entry(self.config_entry, data=data)
            return self.async_abort(reason="rotated", description_placeholders=_urls(self.hass, data, self._options))
        schema = vol.Schema({
            vol.Optional(CONF_NEW_TOKEN, default=False): BooleanSelector(),
            vol.Optional(CONF_NEW_WEBHOOK, default=False): BooleanSelector(),
        })
        return self.async_show_form(step_id="rotate", data_schema=schema)
