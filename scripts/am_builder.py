#!/usr/bin/env python3
"""
AbsentMotion / Alight Motion XML Builder (JSON spec -> calibrated <scene> XML).
Auto-applies verified rules from calibration_profile.json:
  - shape.size in JSON = FULL px [w, h] -> emitted as HALF-SIZE [w/2, h/2]
  - text.size_px in JSON = visual px -> emitted as size_px / 2.3 (1080px base)
  - colors normalized to #AARRGGBB uppercase (alpha-first)
  - booleans emitted as "true"/"false"
  - validates unique IDs, time bounds, colors, and strictly increasing keyframes [0..1]
"""
import argparse
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
PROFILE_PATH = HERE.parent / "calibration_profile.json"
DEFAULT_TEXT_SCALE = 2.3


def f(x):
    return f"{float(x):.6f}"


def fmt_vec(arr):
    if len(arr) == 3:
        return f"{f(arr[0])},{f(arr[1])},{f(arr[2])}"
    return f"{f(arr[0])},{f(arr[1])}"


def fmt_color(c):
    s = str(c).strip().lstrip("#")
    if len(s) == 6:
        s = "FF" + s
    if len(s) != 8 or not re.match(r"^[0-9A-Fa-f]{8}$", s):
        raise ValueError(f"Invalid color hex: {c!r} (expected #RRGGBB or #AARRGGBB)")
    return "#" + s.upper()


def is_kf_list(val):
    return isinstance(val, list) and len(val) > 0 and isinstance(val[0], dict) and "t" in val[0] and "v" in val[0]


def emit_kfs(kfs, indent, ptype=None):
    lines = []
    for k in kfs:
        t = f(k["t"])
        v = k["v"]
        if isinstance(v, str) and v.startswith("#"):
            vs = fmt_color(v)
        elif isinstance(v, (list, tuple)):
            vs = fmt_vec(v)
        elif isinstance(v, bool):
            vs = "true" if v else "false"
        elif isinstance(v, (int, float)) and ptype != "int":
            vs = f(v)
        else:
            vs = str(v)
        e = k.get("e")
        lines.append(f'{indent}<kf t="{t}" v="{vs}"' + (f' e="{escape(str(e))}"' if e else "") + " />")
    return "\n".join(lines)


def emit_tchild(tag, val, indent):
    if is_kf_list(val):
        return f"{indent}<{tag}>\n{emit_kfs(val, indent + '  ')}\n{indent}</{tag}>"
    if isinstance(val, (list, tuple)):
        return f'{indent}<{tag} value="{fmt_vec(val)}" />'
    return f'{indent}<{tag} value="{f(val)}" />'


def emit_transform(tf, indent):
    if not tf:
        return ""
    lines = [f"{indent}<transform>"]
    for key in ("location", "scale", "rotation", "pivot", "opacity"):
        if key in tf and tf[key] is not None:
            lines.append(emit_tchild(key, tf[key], indent + "  "))
    lines.append(f"{indent}</transform>")
    return "\n".join(lines)


def emit_prop(name, ptype, val, indent):
    if is_kf_list(val):
        return f'{indent}<property name="{name}" type="{ptype}">\n{emit_kfs(val, indent + "  ", ptype)}\n{indent}</property>'
    if isinstance(val, str) and val.startswith("#"):
        vs = fmt_color(val)
    elif isinstance(val, bool):
        vs = "true" if val else "false"
    elif isinstance(val, (list, tuple)):
        vs = fmt_vec(val)
    elif ptype == "int":
        vs = str(int(val))
    elif isinstance(val, (int, float)):
        vs = f(val)
    else:
        vs = str(val)
    return f'{indent}<property name="{name}" type="{ptype}" value="{escape(vs)}" />'


def expand_effect_preset(eff):
    """Expand concise effect shortcut dict into (id, locally_applied, [(name, type, val), ...])."""
    if "id" in eff and "properties" in eff:
        props = [(k, v["type"], v["value"]) for k, v in eff["properties"].items()]
        return eff["id"], bool(eff.get("locally_applied", True)), props

    preset = eff.get("preset", "")
    if preset == "glass":
        return "com.alightcreative.effect.glass", True, [
            ("radius", "float", eff.get("radius", 42.0)),
            ("angle_d", "float", eff.get("angle_d", 45.0)),
            ("angle_s", "float", eff.get("angle_s", 45.0)),
            ("color_d", "color", eff.get("color_d", "#FFFFFFFF")),
            ("color_s", "color", eff.get("color_s", "#FFFFFFFF")),
            ("intensity_d", "float", eff.get("intensity_d", 0.14)),
            ("intensity_s", "float", eff.get("intensity_s", 0.72)),
            ("elevation_d", "float", eff.get("elevation_d", 1.0)),
            ("elevation_s", "float", eff.get("elevation_s", 2.4)),
            ("spec", "float", eff.get("spec", 30.0)),
            ("refract", "float", eff.get("refract", 0.18)),
            ("fill", "float", eff.get("fill", 0.0)),
        ]
    if preset == "flip3":
        return "com.alightcreative.effects.flip3", True, [
            ("angle", "float", eff.get("angle", 0.0)),
            ("axis", "float", eff.get("axis", 6.0)),
            ("pivot", "vec2", eff.get("pivot", [0.0, 0.0])),
            ("crop", "float", eff.get("crop", 0.0)),
            ("zdist", "float", eff.get("zdist", 0.55)),
            ("solid", "bool", bool(eff.get("solid", False))),
            ("solidColor", "color", eff.get("solid_color", "#FF24263A")),
            ("thickness", "float", eff.get("thickness", 2.0)),
            ("enableLight", "bool", bool(eff.get("enable_light", True))),
            ("lightIntensity", "float", eff.get("light_intensity", 0.72)),
            ("lightColor", "color", eff.get("light_color", "#FFF0EEFA")),
            ("shine", "float", eff.get("shine", 0.70)),
            ("spec", "float", eff.get("spec", 28.0)),
            ("ambient", "float", eff.get("ambient", 0.28)),
            ("lightDir", "vec2", eff.get("light_dir", [75.0, -75.0])),
            ("lightDepth", "float", eff.get("light_depth", -100.0)),
        ]
    if preset == "gaussianblur":
        return "com.alightcreative.effects.gaussianblur", True, [("strength", "float", eff.get("strength", 0.35))]
    if preset == "motionblur":
        return "com.alightcreative.effects.motionblur", True, [
            ("tune", "float", eff.get("tune", 1.0)),
            ("useAngle", "bool", bool(eff.get("use_angle", True))),
            ("usePos", "bool", bool(eff.get("use_pos", True))),
            ("useScale", "bool", bool(eff.get("use_scale", True))),
        ]
    if preset == "oscillate2":
        return "com.alightcreative.effects.oscillate2", True, [
            ("angle", "float", eff.get("angle", 30.0)),
            ("freq", "float", eff.get("freq", 0.5)),
            ("mag", "float", eff.get("mag", 24.0)),
            ("type", "int", eff.get("type", 0)),
            ("phase", "float", eff.get("phase", 0.0)),
        ]
    if preset == "swing2":
        return "com.alightcreative.effects.swing2", True, [
            ("freq", "float", eff.get("freq", 0.6)),
            ("a1", "float", eff.get("a1", -3.0)),
            ("a2", "float", eff.get("a2", 3.0)),
            ("phase", "float", eff.get("phase", 0.0)),
            ("type", "int", eff.get("type", 0)),
        ]
    if preset == "pulsate2":
        return "com.alightcreative.effects.pulsate2", True, [
            ("freq", "float", eff.get("freq", 0.9)),
            ("maxsize", "float", eff.get("maxsize", 1.2)),
            ("minsize", "float", eff.get("minsize", 0.95)),
            ("phase", "float", eff.get("phase", 0.0)),
            ("type", "int", eff.get("type", 1)),
        ]
    if preset == "softglow":
        return "com.alightcreative.effects.softglow", True, [
            ("strength", "float", eff.get("strength", 0.22)),
            ("brightness", "float", eff.get("brightness", 1.0)),
            ("contrast", "float", eff.get("contrast", 0.18)),
            ("highlights", "float", eff.get("highlights", 0.5)),
            ("color", "color", eff.get("color", "#FFFFFFFF")),
            ("blend", "float", eff.get("blend", 0.25)),
            ("alpha", "float", eff.get("alpha", 0.8)),
            ("outsideAlpha", "float", eff.get("outside_alpha", 0.35)),
        ]
    if preset == "spin":
        return "com.alightcreative.effects.spin", True, [("rpm", "float", eff.get("rpm", 18.0))]
    if preset == "shake2":
        return "com.alightcreative.effects.shake2", True, [
            ("angle", "float", eff.get("angle", 0.0)),
            ("evolution", "float", eff.get("evolution", 0.0)),
            ("freq", "float", eff.get("freq", 3.0)),
            ("mag", "float", eff.get("mag", 12.0)),
            ("seed", "float", eff.get("seed", 0.25)),
            ("slack", "float", eff.get("slack", 0.5)),
            ("zshake", "float", eff.get("zshake", 0.0)),
        ]
    if preset == "textprogress":
        return "com.alightcreative.effects.textprogress", True, [
            ("start", "float", eff.get("start", 0.0)),
            ("end", "float", eff.get("end", 1.0)),
            ("cursor", "int", eff.get("cursor", 0)),
            ("blink", "bool", bool(eff.get("blink", False))),
        ]
    if preset == "textrand":
        return "com.alightcreative.effects.textrand", True, [
            ("amount", "float", eff.get("amount", 0.0)),
            ("charset", "int", eff.get("charset", 0)),
            ("start", "float", eff.get("start", 0.0)),
            ("end", "float", eff.get("end", 1.0)),
            ("evo", "float", eff.get("evo", 0.0)),
            ("seed", "float", eff.get("seed", 1.0)),
            ("preserveSpace", "bool", bool(eff.get("preserve_space", True))),
        ]
    if preset == "vignette":
        return "com.alightcreative.effects.vignette", True, [
            ("scale", "float", eff.get("scale", 0.95)),
            ("roundness", "float", eff.get("roundness", 1.35)),
            ("feather", "float", eff.get("feather", 0.65)),
            ("strength", "float", eff.get("strength", 0.42)),
            ("tint", "float", eff.get("tint", 0.12)),
            ("overlaycolor", "color", eff.get("overlay_color", "#FF05060C")),
            ("punchout", "bool", bool(eff.get("punchout", False))),
        ]
    raise ValueError(f"Unknown effect preset: {preset!r} (or supply explicit 'id' and 'properties').")


def emit_border(b, indent):
    direction = b.get("direction", "inside")
    col = b.get("color", "#FFFFFFFF")
    sz = b.get("size", 2.0)
    lines = [f'{indent}<border direction="{direction}" id="1">']
    if is_kf_list(col):
        lines.append(f"{indent}  <color>\n{emit_kfs(col, indent + '    ')}\n{indent}  </color>")
    else:
        lines.append(f'{indent}  <color value="{fmt_color(col)}" />')
    if is_kf_list(sz):
        lines.append(f"{indent}  <size>\n{emit_kfs(sz, indent + '    ')}\n{indent}  </size>")
    else:
        lines.append(f'{indent}  <size value="{f(sz)}" />')
    lines.append(f"{indent}</border>")
    return "\n".join(lines)


def emit_shadow(s, indent):
    return "\n".join([
        f'{indent}<shadow direction="{s.get("direction", "outside")}">',
        f'{indent}  <color value="{fmt_color(s.get("color", "#FF04050B"))}" />',
        f'{indent}  <opacity value="{f(s.get("opacity", 0.55))}" />',
        f'{indent}  <size value="{f(s.get("size", 22.0))}" />',
        f'{indent}  <hardness value="{f(s.get("hardness", 0.0))}" />',
        f'{indent}  <offset value="{fmt_vec(s.get("offset", [0.0, 22.0]))}" />',
        f"{indent}</shadow>",
    ])


def emit_path_stroke(ps, indent):
    return "\n".join([
        f'{indent}<path-stroke direction="{ps.get("direction", "centered")}">',
        f'{indent}  <color value="{fmt_color(ps.get("color", "#FFFFFFFF"))}" />',
        f'{indent}  <size value="{f(ps.get("size", 12.0))}" />',
        f"{indent}</path-stroke>",
    ])


def emit_layer(layer, default_end_ms, text_scale, indent="  "):
    ltype = layer["type"]
    lid = str(layer["id"])
    label = escape(str(layer.get("label", f"{ltype}#{lid}")))
    s_ms = int(layer.get("start_ms", 0))
    e_ms = int(layer.get("end_ms", default_end_ms))
    parent_attr = f' parent="{layer["parent"]}"' if layer.get("parent") is not None else ""
    clip_attr = ' clippingMask="true"' if layer.get("clipping_mask") else ""
    blend_attr = f' blending="{layer["blending"]}"' if layer.get("blending") else ""
    hidden_attr = ' hidden="true"' if layer.get("hidden") else ""

    if ltype == "nullobj":
        lines = [f'{indent}<nullobj id="{lid}" label="{label}" startTime="{s_ms}" endTime="{e_ms}"{parent_attr}{hidden_attr}>']
        tf = emit_transform(layer.get("transform"), indent + "  ")
        if tf:
            lines.append(tf)
        for eff in layer.get("effects", []):
            eid, la, props = expand_effect_preset(eff)
            lines.append(f'{indent}  <effect id="{eid}" locallyApplied="{"true" if la else "false"}">')
            for pn, pt, pv in props:
                lines.append(emit_prop(pn, pt, pv, indent + "    "))
            lines.append(f"{indent}  </effect>")
        lines.append(f"{indent}</nullobj>")
        return "\n".join(lines)

    if ltype == "audio":
        src = escape(str(layer["src"]))
        out_ms = int(layer.get("out_ms", e_ms - s_ms))
        lines = [
            f'{indent}<audio id="{lid}" label="{label}" startTime="{s_ms}" endTime="{e_ms}" src="{src}" outTime="{out_ms}" mediaFillMode="fill">',
            f'{indent}  <gain value="{f(layer.get("gain", 1.0))}" />',
            f"{indent}</audio>",
        ]
        return "\n".join(lines)

    if ltype == "embedScene":
        inner = layer["scene"]
        iw = int(inner.get("width", 480))
        ih = int(inner.get("height", 480))
        idur = int(inner.get("duration_ms", e_ms - s_ms))
        ifps = inner.get("fps", 60)
        ibg = fmt_color(inner.get("bgcolor", "#00000000"))
        lines = [f'{indent}<embedScene id="{lid}" label="{label}" startTime="{s_ms}" endTime="{e_ms}"{parent_attr}{clip_attr}{hidden_attr}>']
        tf = emit_transform(layer.get("transform"), indent + "  ")
        if tf:
            lines.append(tf)
        lines.append(f'{indent}  <scene title="" width="{iw}" height="{ih}" exportWidth="{iw}" exportHeight="{ih}" bgcolor="{ibg}" totalTime="{idur}" fps="{ifps}" retime="off">')
        for child in inner.get("layers", []):
            lines.append(emit_layer(child, idur, text_scale, indent + "    "))
        lines.append(f"{indent}  </scene>")
        lines.append(f"{indent}</embedScene>")
        return "\n".join(lines)

    if ltype == "text":
        size_px = float(layer.get("size_px", 36))
        xml_size = size_px / text_scale
        font = escape(str(layer.get("font", "googlefonts?name=Roboto&weight=500")))
        wrap = int(layer.get("wrap_width", 680))
        align = layer.get("align", "center")
        fill = fmt_color(layer.get("fill", "#FFFFFFFF"))
        lines = [
            f'{indent}<text id="{lid}" label="{label}" startTime="{s_ms}" endTime="{e_ms}" fillType="color" '
            f'size="{f(xml_size)}" font="{font}" wrapWidth="{wrap}" align="{align}"{parent_attr}{clip_attr}{blend_attr}{hidden_attr}>'
        ]
        tf = emit_transform(layer.get("transform"), indent + "  ")
        if tf:
            lines.append(tf)
        lines.append(f'{indent}  <fillColor value="{fill}" />')
        lines.append(f'{indent}  <content>{escape(str(layer.get("content", "")))}</content>')
        if layer.get("shadow"):
            lines.append(emit_shadow(layer["shadow"], indent + "  "))
        for eff in layer.get("effects", []):
            eid, la, props = expand_effect_preset(eff)
            lines.append(f'{indent}  <effect id="{eid}" locallyApplied="{"true" if la else "false"}">')
            for pn, pt, pv in props:
                lines.append(emit_prop(pn, pt, pv, indent + "    "))
            lines.append(f"{indent}  </effect>")
        lines.append(f"{indent}</text>")
        return "\n".join(lines)

    if ltype == "shape":
        shape = layer.get("shape", ".rect")
        fill_image = layer.get("fill_image")
        gradient = layer.get("gradient")
        fill = layer.get("fill")
        if fill_image:
            ft = "media"
            extra = f' fillImage="{escape(str(fill_image))}"'
        elif gradient:
            ft = "gradient"
            extra = ""
        elif fill is None:
            ft = "none"
            extra = ""
        else:
            ft = "color"
            extra = ""
        mfm = layer.get("media_fill_mode", "fill")
        lines = [
            f'{indent}<shape id="{lid}" label="{label}" startTime="{s_ms}" endTime="{e_ms}" fillType="{ft}" '
            f'mediaFillMode="{mfm}" s="{shape}"{extra}{parent_attr}{clip_attr}{blend_attr}{hidden_attr}>'
        ]
        tf = emit_transform(layer.get("transform"), indent + "  ")
        if tf:
            lines.append(tf)
        if gradient:
            st = fmt_vec(gradient.get("start", [0.0, 0.0]))
            en = fmt_vec(gradient.get("end", [1.0, 1.0]))
            lines.append(
                f'{indent}  <gradient type="{gradient.get("type", "linear")}" '
                f'startColor="{fmt_color(gradient["start_color"])}" '
                f'endColor="{fmt_color(gradient["end_color"])}" start="{st}" end="{en}" />'
            )
        elif ft == "color":
            lines.append(f'{indent}  <fillColor value="{fmt_color(fill)}" />')
        if layer.get("border"):
            lines.append(emit_border(layer["border"], indent + "  "))
        if layer.get("shadow"):
            lines.append(emit_shadow(layer["shadow"], indent + "  "))
        if layer.get("path_stroke"):
            lines.append(emit_path_stroke(layer["path_stroke"], indent + "  "))

        # Full-px [w, h] in JSON -> HALF-SIZE [w/2, h/2] in XML (verified V1-V3)
        if "size" in layer:
            sw, sh = layer["size"]
            lines.append(emit_prop("size", "vec2", [sw / 2.0, sh / 2.0], indent + "  "))
        if "corner_radius" in layer:
            lines.append(emit_prop("cornerRadius", "float", float(layer["corner_radius"]), indent + "  "))
        for pname, pspec in (layer.get("properties") or {}).items():
            lines.append(emit_prop(pname, pspec["type"], pspec["value"], indent + "  "))

        for eff in layer.get("effects", []):
            eid, la, props = expand_effect_preset(eff)
            lines.append(f'{indent}  <effect id="{eid}" locallyApplied="{"true" if la else "false"}">')
            for pn, pt, pv in props:
                lines.append(emit_prop(pn, pt, pv, indent + "    "))
            lines.append(f"{indent}  </effect>")
        lines.append(f"{indent}</shape>")
        return "\n".join(lines)

    raise ValueError(f"Unsupported layer type: {ltype!r}")


def validate_xml(xml_text):
    root = ET.fromstring(xml_text)
    ids = []
    total = int(root.get("totalTime", "0"))
    for el in root.iter():
        if el.tag in ("shape", "text", "nullobj", "embedScene", "audio", "camera"):
            ids.append(el.get("id"))
            st, en = int(el.get("startTime", "0")), int(el.get("endTime", "0"))
            if not (0 <= st < en <= max(total, en)):
                raise ValueError(f"Invalid layer timing on id={el.get('id')}: {st}..{en}")
        for attr in ("value", "bgcolor", "startColor", "endColor"):
            v = el.get(attr, "")
            if v.startswith("#") and not re.match(r"^#[0-9A-F]{8}$", v):
                raise ValueError(f"Invalid #AARRGGBB color {v!r} on <{el.tag} {attr}=...>")
        kfs = el.findall("kf")
        if kfs:
            ts = [float(k.get("t")) for k in kfs]
            if ts[0] < 0.0 or ts[-1] > 1.0 or any(ts[i] >= ts[i + 1] for i in range(len(ts) - 1)):
                raise ValueError(f"Non-monotonic or out-of-range kf t on <{el.tag} name={el.get('name')}>: {ts}")
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate layer IDs detected!")
    return len(ids)


def build_xml(spec):
    header = {
        "amver": "1028425",
        "ffver": "106",
        "am": "com.alightcreative.motion/5.0.273.1028425",
        "amplatform": "android",
        "precompose": "dynamicResolution",
        "retime": "freeze",
        "retimeAdaptFPS": "false",
    }
    if PROFILE_PATH.exists():
        prof = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
        header.update(prof.get("header", {}))

    width = int(spec.get("width", 1080))
    height = int(spec.get("height", 1080))
    fps = spec.get("fps", 60)
    dur = int(spec.get("duration_ms", 10000))
    bgcolor = fmt_color(spec.get("bgcolor", "#FF12131F"))
    title = escape(str(spec.get("title", "AbsentMotion Template")))
    # Keep text calibrated relative to 1080px canvas width
    text_scale = float(spec.get("text_scale", DEFAULT_TEXT_SCALE))

    lines = [
        "<?xml version='1.0' encoding='UTF-8' ?>",
        f'<scene title="{title}" width="{width}" height="{height}" '
        f'exportWidth="{int(spec.get("export_width", width))}" exportHeight="{int(spec.get("export_height", height))}" '
        f'precompose="{header["precompose"]}" bgcolor="{bgcolor}" totalTime="{dur}" fps="{fps}" '
        f'amver="{header["amver"]}" ffver="{header["ffver"]}" am="{header["am"]}" '
        f'amplatform="{header["amplatform"]}" retime="{header["retime"]}" retimeAdaptFPS="{header["retimeAdaptFPS"]}">'
    ]
    for m in spec.get("media", []):
        attrs = [f'uri="{escape(str(m["uri"]))}"']
        for k in ("filename", "title", "type", "size", "width", "height", "duration", "fps", "orientation"):
            if k in m and m[k] is not None:
                attrs.append(f'{k}="{escape(str(m[k]))}"')
        lines.append(f"  <media {' '.join(attrs)} />")
    for bm in spec.get("bookmarks", []):
        lines.append(f'  <bookmark t="{int(bm)}" />')
    for layer in spec.get("layers", []):
        lines.append(emit_layer(layer, dur, text_scale, "  "))
    lines.append("</scene>")
    lines.append("")
    xml_text = "\n".join(lines)
    count = validate_xml(xml_text)
    return xml_text, count


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec_json")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    spec = json.loads(Path(args.spec_json).read_text(encoding="utf-8"))
    xml_text, count = build_xml(spec)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(xml_text, encoding="utf-8")
    print(f"BUILD_OK: {out} ({count} nodes, {len(xml_text)} bytes)")


if __name__ == "__main__":
    main()
