#!/usr/bin/env python3
"""
miao_color.py — Tiêm bộ lọc chỉnh màu sân cỏ (DM_MIAO_COLOR, credit: miaomiaochinhmau)
và bộ lọc làm nét CAS (DM_MIAO_SHARP — Contrast Adaptive Sharpening 5-tap)
vào present fragment shader Metal trong engine nxnative/NX2Apple:
  - DM_MIAO_COLOR:
      0 = Mặc định (Gốc)
      1 = Cỏ tươi sống động (tăng độ bão hòa + tươi màu cỏ + tương phản nhẹ)
      2 = Điện ảnh (tương phản ấm kiểu truyền hình bóng đá)
  - DM_MIAO_SHARP:
      0 = Tắt
      1 = Nhẹ (Khuyên dùng, CAS strength 0.35 — sắc nét tự nhiên không gai viền)
      2 = Sắc nét (CAS+, strength 0.65 — nét căng kiểu ReShade PC)

Tự động quét cả dm/gfx và dm/host (.metal, host_msl*.py, nvn_mtl.m) và gắn truyền
MTLFunctionConstantValues (index 298 = sharp, 299 = color) từ biến môi trường;
nếu không khớp chữ ký an toàn sẽ bỏ qua sạch để tuyệt đối không làm lỗi biên dịch Metal.
"""

import argparse
import re
from pathlib import Path


MSL_COLOR_AND_CAS_HELPER = r"""
// === MIAO COLOR FILTER (miaomiaochinhmau) + CAS SHARPENING ===
constant uint miao_sharp_mode [[function_constant(298)]];
constant uint miao_color_mode [[function_constant(299)]];

static inline float4 miao_apply_cas(
    texture2d<float> tex,
    sampler smp,
    float2 uv,
    float4 center,
    uint sharp_mode
) {
    if (sharp_mode == 0u) return center;
    float w = max(float(tex.get_width()), 1.0f);
    float h = max(float(tex.get_height()), 1.0f);
    float2 px = float2(1.0f / w, 1.0f / h);

    float3 c = center.rgb;
    float3 n = tex.sample(smp, uv + float2(0.0f, -px.y)).rgb;
    float3 s = tex.sample(smp, uv + float2(0.0f,  px.y)).rgb;
    float3 e = tex.sample(smp, uv + float2( px.x, 0.0f)).rgb;
    float3 w_c = tex.sample(smp, uv + float2(-px.x, 0.0f)).rgb;

    float3 mn = min(c, min(min(n, s), min(e, w_c)));
    float3 mx = max(c, max(max(n, s), max(e, w_c)));
    float3 avg = 0.25f * (n + s + e + w_c);

    float3 contrast = mx - mn;
    float strength = (sharp_mode == 2u) ? 0.65f : 0.35f;
    float3 adaptive = strength * clamp(1.0f - contrast * 1.15f, 0.20f, 1.0f);
    float3 sharpened = c + (c - avg) * adaptive;
    return float4(clamp(sharpened, mn, mx), center.a);
}

static inline float4 miao_apply_color_filter(float4 c, uint mode) {
    if (mode == 0u) return c;
    float3 rgb = c.rgb;
    float luma = dot(rgb, float3(0.2126f, 0.7152f, 0.0722f));
    if (mode == 1u) {
        rgb = mix(float3(luma), rgb, 1.24f);
        rgb = (rgb - 0.5f) * 1.07f + 0.5f;
        rgb.g *= 1.045f;
    } else if (mode == 2u) {
        rgb = mix(float3(luma), rgb, 1.12f);
        rgb = (rgb - 0.5f) * 1.13f + 0.495f;
        rgb.r *= 1.035f;
        rgb.b *= 0.965f;
    }
    return float4(clamp(rgb, 0.0f, 1.0f), c.a);
}
"""

OBJC_FC_HELPER = r"""
// === MIAO PRESENT FUNCTION CONSTANTS (DM_MIAO_COLOR + DM_MIAO_SHARP) ===
static MTLFunctionConstantValues *miao_present_fc_values(void) {
    MTLFunctionConstantValues *cv = [[MTLFunctionConstantValues alloc] init];
    const char *cs = getenv("DM_MIAO_SHARP");
    const char *cc = getenv("DM_MIAO_COLOR");
    uint32_t sharp_mode = (cs && cs[0]) ? (uint32_t)atoi(cs) : 1u;
    uint32_t color_mode = (cc && cc[0]) ? (uint32_t)atoi(cc) : 0u;
    [cv setConstantValue:&sharp_mode type:MTLDataTypeUInt atIndex:298];
    [cv setConstantValue:&color_mode type:MTLDataTypeUInt atIndex:299];
    return cv;
}
"""


def _bind_fc_in_nvn_mtl(engine_dir: Path, fn_name: str) -> None:
    """Truyền MTLFunctionConstantValues (298=sharp, 299=color) khi nvn_mtl.m nạp hàm present fragment."""
    nvn_mtl = engine_dir / "dm/gfx/nvn/nvn_mtl.m"
    if not nvn_mtl.is_file():
        return
    src = nvn_mtl.read_text(encoding="utf-8", errors="ignore")
    if "miao_present_fc_values" in src:
        return
    pat = re.compile(
        r"(\[[^\]]+\s+newFunctionWithName:\s*@\"" + re.escape(fn_name) + r"\"\s*)\]"
    )
    if not pat.search(src):
        return
    updated = pat.sub(
        r"\1constantValues:miao_present_fc_values() error:nil]",
        src,
        count=2,
    )
    # Chèn helper ngay sau dòng #import/#include cuối ở phần đầu file
    m_imp = None
    for m in re.finditer(r"^[ \t]*#(?:import|include)[ \t]+[^\n]+\n", updated[:6000], flags=re.MULTILINE):
        m_imp = m
    if m_imp:
        updated = updated[: m_imp.end()] + OBJC_FC_HELPER + "\n" + updated[m_imp.end() :]
    else:
        updated = OBJC_FC_HELPER + "\n" + updated
    nvn_mtl.write_text(updated, encoding="utf-8")
    print(f"[COLOR] Đã gắn truyền biến DM_MIAO_COLOR & DM_MIAO_SHARP vào nvn_mtl.m ({fn_name})!")


def patch_color_shader(engine_dir: Path) -> None:
    search_roots = [engine_dir / "dm/gfx", engine_dir / "dm/host"]
    candidates = []
    seen = set()
    for root in search_roots:
        if not root.is_dir():
            continue
        for pat in ("*.metal", "*msl*.py", "*present*.m", "nvn_mtl.m"):
            for p in sorted(root.rglob(pat)):
                if p not in seen and "gen" not in p.parts:
                    seen.add(p)
                    candidates.append(p)

    # Ưu tiên .metal và host_msl*.py trước nvn_mtl.m
    candidates.sort(key=lambda p: (0 if p.suffix == ".metal" else (1 if p.suffix == ".py" else 2), p.name))

    patched_any = False
    for f in candidates:
        src = f.read_text(encoding="utf-8", errors="ignore")
        if "miao_apply_color_filter" in src:
            print(f"[COLOR] {f.name} đã có bộ lọc màu + CAS miaomiaochinhmau.")
            return

        # Tìm hàm fragment present/blit trả về float4 (hỗ trợ [[texture(0)]], [[sampler(0)]] có ngoặc lồng nhau)
        m_hdr = re.search(
            r"fragment\s+float4\s+(\w*(?:present|blit|disp|copy|swap)\w*)\s*\(",
            src,
            flags=re.IGNORECASE,
        )
        if not m_hdr:
            continue

        # Bỏ qua nếu hàm nằm trong C string literal bị escape nhiều dòng kiểu \"...\" trong .m
        if f.suffix == ".m":
            line_start = src.rfind("\n", 0, m_hdr.start()) + 1
            if '\\n"' in src[line_start : m_hdr.start() + 200]:
                continue

        fn_name = m_hdr.group(1)
        p_start = m_hdr.end() - 1
        depth = 0
        p_end = -1
        for idx in range(p_start, min(len(src), p_start + 2000)):
            ch = src[idx]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    p_end = idx
                    break
        if p_end == -1:
            continue

        m_brace = re.match(r"\s*\{", src[p_end + 1 :])
        if not m_brace:
            continue

        body_start = p_end + 1 + m_brace.end()
        m_ret = re.search(r"return\s+([^;\n]+);", src[body_start : body_start + 1500])
        if not m_ret:
            continue

        params_str = src[p_start + 1 : p_end]
        header_str = src[m_hdr.start() : body_start]
        body_str = src[body_start : body_start + m_ret.start()]
        ret_expr = m_ret.group(1).strip()
        match_start = m_hdr.start()
        match_end = body_start + m_ret.end()

        if "sample" not in ret_expr and "color" not in ret_expr and ret_expr not in ("c", "col", "out", "rgba"):
            continue

        m_sample = re.search(
            r"([A-Za-z_]\w*)\s*\.\s*sample\s*\(\s*([A-Za-z_]\w*)\s*,\s*([A-Za-z0-9_.]+)\s*\)",
            body_str + " " + ret_expr,
        )
        has_tex2d_float = bool(re.search(r"texture2d\s*<\s*float\s*>", params_str))

        if m_sample and has_tex2d_float:
            tex_var, smp_var, uv_var = m_sample.group(1), m_sample.group(2), m_sample.group(3)
            expr_with_cas = (
                f"miao_apply_cas({tex_var}, {smp_var}, {uv_var}, {ret_expr}, "
                f"is_function_constant_defined(miao_sharp_mode) ? miao_sharp_mode : 1u)"
            )
            mode_note = "bộ lọc màu + làm nét CAS 5-tap"
        else:
            expr_with_cas = ret_expr
            mode_note = "bộ lọc màu (bỏ qua CAS vì không khớp texture2d<float>)"

        new_ret = (
            f"return miao_apply_color_filter({expr_with_cas}, "
            f"is_function_constant_defined(miao_color_mode) ? miao_color_mode : 0u);"
        )
        new_block = header_str + body_str + new_ret
        updated = src[:match_start] + MSL_COLOR_AND_CAS_HELPER + "\n" + new_block + src[match_end:]
        f.write_text(updated, encoding="utf-8")
        print(f"[COLOR] Đã tiêm {mode_note} (miaomiaochinhmau) vào {f.relative_to(engine_dir)} ({fn_name})!")
        _bind_fc_in_nvn_mtl(engine_dir, fn_name)
        patched_any = True
        break

    if not patched_any:
        print(f"[COLOR] Quét {len(candidates)} file ({[c.name for c in candidates[:8]]}) chưa khớp chữ ký present shader an toàn — bỏ qua.")


def main():
    ap = argparse.ArgumentParser(description="Tiêm bộ lọc màu + làm nét CAS vào Metal present shader")
    ap.add_argument("--engine-dir", type=Path, required=True, help="Thư mục engine nxnative")
    args = ap.parse_args()
    patch_color_shader(args.engine_dir.resolve())


if __name__ == "__main__":
    main()