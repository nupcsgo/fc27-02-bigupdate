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

Tự động quét cả file .metal và host_msl.py; nếu không khớp chữ ký an toàn sẽ bỏ qua sạch
để tuyệt đối không làm lỗi biên dịch Metal.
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

    // Contrast-adaptive weight: giảm làm nét ở vùng tương phản quá gắt để tránh viền trắng (halo)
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
        // Cỏ tươi sống động
        rgb = mix(float3(luma), rgb, 1.24f);
        rgb = (rgb - 0.5f) * 1.07f + 0.5f;
        rgb.g *= 1.045f;
    } else if (mode == 2u) {
        // Điện ảnh
        rgb = mix(float3(luma), rgb, 1.12f);
        rgb = (rgb - 0.5f) * 1.13f + 0.495f;
        rgb.r *= 1.035f;
        rgb.b *= 0.965f;
    }
    return float4(clamp(rgb, 0.0f, 1.0f), c.a);
}
"""


def patch_color_shader(engine_dir: Path) -> None:
    gfx_root = engine_dir / "dm/gfx"
    if not gfx_root.is_dir():
        print(f"[COLOR] Không tìm thấy {gfx_root} — bỏ qua.")
        return

    # 1) Tìm file .metal hoặc .py chứa fragment present shader (mở rộng mẫu khớp cho NX2Apple)
    candidates = list(gfx_root.rglob("*.metal")) + list(gfx_root.rglob("host_msl*.py"))
    patched_any = False

    for f in candidates:
        src = f.read_text(encoding="utf-8", errors="ignore")
        if "miao_apply_color_filter" in src:
            print(f"[COLOR] {f.name} đã có bộ lọc màu + CAS miaomiaochinhmau.")
            return

        # Tìm hàm fragment present trả về float4 (hỗ trợ [[texture(0)]], [[sampler(0)]] có ngoặc lồng nhau)
        m_hdr = re.search(
            r"fragment\s+float4\s+\w*present\w*\s*\(",
            src,
            flags=re.IGNORECASE,
        )
        if not m_hdr:
            continue

        # Tìm dấu ')' đóng khớp với '(' của danh sách tham số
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

        # Chỉ tiêm khi biểu thức return là float4 / sample an toàn
        if "sample" not in ret_expr and "color" not in ret_expr and ret_expr not in ("c", "col", "out", "rgba"):
            continue

        # Dò xem có đủ (tex, smp, uv) từ lệnh .sample(smp, uv) để bật CAS 5-tap an toàn hay không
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
        print(f"[COLOR] Đã tiêm {mode_note} (miaomiaochinhmau) vào {f.relative_to(engine_dir)}!")
        patched_any = True
        break

    if not patched_any:
        print("[COLOR] Không khớp chữ ký present fragment shader an toàn — bỏ qua để tránh lỗi biên dịch Metal.")


def main():
    ap = argparse.ArgumentParser(description="Tiêm bộ lọc màu + làm nét CAS vào Metal present shader")
    ap.add_argument("--engine-dir", type=Path, required=True, help="Thư mục engine nxnative")
    args = ap.parse_args()
    patch_color_shader(args.engine_dir.resolve())


if __name__ == "__main__":
    main()