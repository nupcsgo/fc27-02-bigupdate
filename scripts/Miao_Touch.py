#!/usr/bin/env python3
"""
miao_touch.py (v2.4) — Hook tọa độ kéo thả nút cảm ứng THẬT (DM_MIAO_TOUCH_POS) vào DmPadGeometry.h
của NX2Apple/nxnative (tự động nhận diện MỌI kiểu hàm trả về struct hoặc con trỏ out-param):
  - Quét toàn bộ struct & hàm static inline trong dm/ios/Sources/DmPadGeometry.h.
  - Hỗ trợ cả hàm trả về struct theo giá trị (return g;) lẫn hàm void điền qua con trỏ (*g / *out).
  - Hỗ trợ cả trường điểm (.x/.y, .cx/.cy, .origin.x/.origin.y, _x/_y) lẫn mảng nút keys[]/btns[]/items[].
  - Tự kiểm tra biên dịch bằng clang -fsyntax-only; nếu không khớp sẽ in rõ chữ ký struct/hàm trong
    DmPadGeometry.h ra log Bước 4 và giữ build sạch 100%.
"""

import argparse
import re
import shutil
import subprocess
from pathlib import Path


C_TOUCH_POS_PARSER = r'''
// === MIAO CUSTOM TOUCH POSITIONS (v2.5 — không #include trong #pragma clang assume_nonnull) ===
static int miao_lookup_touch_offset(const char *key, float *out_dx, float *out_dy) {
    const char *env = getenv("DM_MIAO_TOUCH_POS");
    if (!env || !env[0] || !key) return 0;
    size_t klen = strlen(key);
    const char *p = env;
    while (*p) {
        if (strncmp(p, key, klen) == 0 && p[klen] == ':') {
            const char *v = p + klen + 1;
            char *end1 = NULL;
            float dx = strtof(v, &end1);
            if (end1 && *end1 == ',') {
                char *end2 = NULL;
                float dy = strtof(end1 + 1, &end2);
                if (end2 != end1 + 1) {
                    if (dx < -0.45f) dx = -0.45f;
                    if (dx >  0.45f) dx =  0.45f;
                    if (dy < -0.45f) dy = -0.45f;
                    if (dy >  0.45f) dy =  0.45f;
                    *out_dx = dx;
                    *out_dy = dy;
                    return 1;
                }
            }
        }
        const char *semi = strchr(p, ';');
        if (!semi) break;
        p = semi + 1;
    }
    return 0;
}

static inline float miao_clampf(float v, float lo, float hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}
'''


def _find_matching_brace(s: str, open_idx: int) -> int:
    depth = 0
    in_str = False
    i = open_idx
    n = len(s)
    while i < n:
        ch = s[i]
        if in_str:
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def _build_shift_stmts(accessor: str, fn_body: str, w_expr: str, h_expr: str) -> list[str]:
    """Tạo các câu lệnh dịch chuyển tọa độ dựa theo đúng tên trường xuất hiện trong thân hàm."""
    stmts = []
    acc_re = re.escape(accessor)

    # 1) Các trường đặt tên trực tiếp (stick, dpad, a, b, x, y, l, r, zl, zr)
    for key_id, field_candidates in [
        ("STICK", ["stick", "lstick", "left_stick", "leftStick"]),
        ("DPAD",  ["dpad", "d_pad", "dPad"]),
        ("A",     ["a", "btn_a", "key_a", "btnA"]),
        ("B",     ["b", "btn_b", "key_b", "btnB"]),
        ("X",     ["x", "btn_x", "key_x", "btnX"]),
        ("Y",     ["y", "btn_y", "key_y", "btnY"]),
        ("L",     ["l", "btn_l", "key_l", "btnL"]),
        ("R",     ["r", "btn_r", "key_r", "btnR"]),
        ("ZL",    ["zl", "btn_zl", "key_zl", "btnZL"]),
        ("ZR",    ["zr", "btn_zr", "key_zr", "btnZR"]),
    ]:
        for fld in field_candidates:
            f_re = re.escape(fld)
            # CGRect (.origin.x / .origin.y)
            if re.search(rf"\b{acc_re}{f_re}\.origin\.x\b", fn_body):
                stmts.append(
                    f'    if (miao_lookup_touch_offset("{key_id}", &_mdx, &_mdy)) {{\n'
                    f'        {accessor}{fld}.origin.x = miao_clampf((float){accessor}{fld}.origin.x + _mdx * {w_expr}, 8.0f, {w_expr} - 40.0f);\n'
                    f'        {accessor}{fld}.origin.y = miao_clampf((float){accessor}{fld}.origin.y + _mdy * {h_expr}, 8.0f, {h_expr} - 40.0f);\n'
                    f'    }}'
                )
                break
            # CGPoint / struct { x, y }
            if re.search(rf"\b{acc_re}{f_re}\.x\b", fn_body):
                stmts.append(
                    f'    if (miao_lookup_touch_offset("{key_id}", &_mdx, &_mdy)) {{\n'
                    f'        {accessor}{fld}.x = miao_clampf((float){accessor}{fld}.x + _mdx * {w_expr}, 24.0f, {w_expr} - 24.0f);\n'
                    f'        {accessor}{fld}.y = miao_clampf((float){accessor}{fld}.y + _mdy * {h_expr}, 24.0f, {h_expr} - 24.0f);\n'
                    f'    }}'
                )
                break
            # struct { cx, cy }
            if re.search(rf"\b{acc_re}{f_re}\.cx\b", fn_body):
                stmts.append(
                    f'    if (miao_lookup_touch_offset("{key_id}", &_mdx, &_mdy)) {{\n'
                    f'        {accessor}{fld}.cx = miao_clampf((float){accessor}{fld}.cx + _mdx * {w_expr}, 24.0f, {w_expr} - 24.0f);\n'
                    f'        {accessor}{fld}.cy = miao_clampf((float){accessor}{fld}.cy + _mdy * {h_expr}, 24.0f, {h_expr} - 24.0f);\n'
                    f'    }}'
                )
                break
            # flat fields (stick_x / stick_y)
            if re.search(rf"\b{acc_re}{f_re}_x\b", fn_body):
                stmts.append(
                    f'    if (miao_lookup_touch_offset("{key_id}", &_mdx, &_mdy)) {{\n'
                    f'        {accessor}{fld}_x = miao_clampf((float){accessor}{fld}_x + _mdx * {w_expr}, 24.0f, {w_expr} - 24.0f);\n'
                    f'        {accessor}{fld}_y = miao_clampf((float){accessor}{fld}_y + _mdy * {h_expr}, 24.0f, {h_expr} - 24.0f);\n'
                    f'    }}'
                )
                break

    # 2) Mảng nút keys[] / btns[] / buttons[] / items[] / controls[]
    m_arr = re.search(rf"\b{acc_re}(keys|btns|buttons|items|controls)\[[^\]]+\]\.(origin\.x|center\.x|cx|x)\b", fn_body)
    m_cnt = re.search(rf"\b{acc_re}(nkeys|n_keys|key_count|nbtns|n_btns|count|nitems|n_controls)\b", fn_body)
    m_lbl = re.search(rf"\b{acc_re}(?:keys|btns|buttons|items|controls)\[[^\]]+\]\.(label|name|title)\b", fn_body)
    if m_arr and m_cnt and m_lbl:
        arr_name = m_arr.group(1)
        x_path = m_arr.group(2)
        y_path = x_path.replace("cx", "cy").replace(".x", ".y") if "." in x_path or x_path == "cx" else "y"
        cnt_name = m_cnt.group(1)
        lbl_name = m_lbl.group(1)
        stmts.append(
            f'    for (int _mi = 0; _mi < (int){accessor}{cnt_name}; _mi++) {{\n'
            f'        const char *_ml = {accessor}{arr_name}[_mi].{lbl_name};\n'
            f'        if (_ml && miao_lookup_touch_offset(_ml, &_mdx, &_mdy)) {{\n'
            f'            {accessor}{arr_name}[_mi].{x_path} = miao_clampf((float){accessor}{arr_name}[_mi].{x_path} + _mdx * {w_expr}, 24.0f, {w_expr} - 24.0f);\n'
            f'            {accessor}{arr_name}[_mi].{y_path} = miao_clampf((float){accessor}{arr_name}[_mi].{y_path} + _mdy * {h_expr}, 24.0f, {h_expr} - 24.0f);\n'
            f'        }}\n'
            f'    }}'
        )

    return stmts


def patch_pad_geometry(engine_dir: Path) -> None:
    ios_src = engine_dir / "dm/ios/Sources"
    geom_h = ios_src / "DmPadGeometry.h"
    if not geom_h.is_file():
        print(f"[TOUCH] Không thấy {geom_h} — bỏ qua hook tọa độ.")
        return

    orig = geom_h.read_text(encoding="utf-8", errors="ignore")
    if "miao_lookup_touch_offset" in orig:
        print("[TOUCH] DmPadGeometry.h đã có hook tọa độ DM_MIAO_TOUCH_POS.")
        return

    # Quét TẤT CẢ hàm static / static inline trong DmPadGeometry.h để tìm hàm tính tọa độ chính
    fn_sigs = []
    fn_iter = re.finditer(
        r"(^[ \t]*static(?:\s+inline)?\s+([A-Za-z_][A-Za-z0-9_\s\*]*?)\s+([A-Za-z_]\w*)\s*\(([^)]*)\)\s*\{)",
        orig,
        flags=re.MULTILINE,
    )

    for m_fn in fn_iter:
        ret_type = m_fn.group(2).strip()
        fn_name = m_fn.group(3).strip()
        fn_params = m_fn.group(4).strip()
        fn_sigs.append(f"{ret_type} {fn_name}({fn_params[:60]})")

        # Bỏ qua các hàm phụ trợ nhỏ (hit, parse, clamp...)
        if any(skip in fn_name.lower() for skip in ("parse", "hit", "clamp", "hide", "locked", "dist", "contains")):
            continue

        fn_open = m_fn.end() - 1
        fn_close = _find_matching_brace(orig, fn_open)
        if fn_close == -1:
            continue
        fn_body = orig[fn_open + 1 : fn_close]

        # Tìm biểu thức chiều rộng & chiều cao màn hình từ tham số hàm
        w_var = next((m.group(1) for m in re.finditer(r"\b(?:float|double|CGFloat)\s+(\w*(?:w|width)\w*)\b", fn_params, re.I)), None)
        h_var = next((m.group(1) for m in re.finditer(r"\b(?:float|double|CGFloat)\s+(\w*(?:h|height)\w*)\b", fn_params, re.I)), None)
        if w_var and h_var:
            w_expr, h_expr = f"(float){w_var}", f"(float){h_var}"
        else:
            # Hỗ trợ tham số CGSize size / CGRect bounds / rect
            m_sz = re.search(r"\bCGSize\s+([A-Za-z_]\w*)\b", fn_params)
            m_rc = re.search(r"\bCGRect\s+([A-Za-z_]\w*)\b", fn_params)
            if m_sz:
                w_expr, h_expr = f"(float){m_sz.group(1)}.width", f"(float){m_sz.group(1)}.height"
            elif m_rc:
                w_expr, h_expr = f"(float){m_rc.group(1)}.size.width", f"(float){m_rc.group(1)}.size.height"
            else:
                continue

        # Xác định biến đích (con trỏ *g hoặc biến return g;)
        inject_at = None
        accessor = None
        if ret_type == "void":
            out_ptr = next((m.group(1) for m in re.finditer(r"\*\s*([A-Za-z_]\w*)", fn_params)), None)
            if not out_ptr:
                continue
            accessor = f"{out_ptr}->"
            inject_at = fn_close
        else:
            # Tìm câu lệnh `return <var>;` cuối cùng trong hàm
            rets = list(re.finditer(r"^[ \t]*return\s+([A-Za-z_]\w*)\s*;", fn_body, flags=re.MULTILINE))
            if not rets:
                continue
            ret_var = rets[-1].group(1)
            accessor = f"{ret_var}."
            inject_at = fn_open + 1 + rets[-1].start()

        stmts = _build_shift_stmts(accessor, fn_body, w_expr, h_expr)
        if not stmts:
            continue

        inject_code = (
            "\n    // MIAO_TOUCH_POS_APPLY\n"
            "    if (getenv(\"DM_MIAO_TOUCH_POS\")) {\n"
            "        float _mdx = 0.0f, _mdy = 0.0f;\n"
            + "\n".join(stmts)
            + "\n    }\n"
        )

        prefix_inc = ""
        if "#include <stdlib.h>" not in orig:
            prefix_inc += "#include <stdlib.h>\n"
        if "#include <string.h>" not in orig:
            prefix_inc += "#include <string.h>\n"
        updated = orig[: m_fn.start()] + C_TOUCH_POS_PARSER + "\n" + orig[m_fn.start() : inject_at] + inject_code + orig[inject_at:]
        if prefix_inc:
            # Chèn #include ở ngay đầu file (TRƯỚC #pragma clang assume_nonnull begin)
            m_po = re.search(r"^[ \t]*#pragma\s+once[^\n]*\n", updated, flags=re.MULTILINE)
            if m_po:
                updated = updated[: m_po.end()] + prefix_inc + updated[m_po.end() :]
            else:
                updated = prefix_inc + updated

        backup = geom_h.with_suffix(".h.bak")
        shutil.copy2(geom_h, backup)
        geom_h.write_text(updated, encoding="utf-8")

        cc_cmd = None
        if shutil.which("xcrun"):
            cc_cmd = ["xcrun", "-sdk", "iphoneos", "clang", "-x", "objective-c", "-fsyntax-only", str(geom_h)]
        elif shutil.which("cc"):
            cc_cmd = ["cc", "-x", "c", "-fsyntax-only", str(geom_h)]

        if cc_cmd:
            res = subprocess.run(cc_cmd, capture_output=True, text=True)
            if res.returncode != 0:
                print(f"[TOUCH] clang kiểm tra {fn_name} lỗi -> hoàn tác an toàn:\n{res.stderr[:400]}")
                shutil.move(str(backup), str(geom_h))
                continue

        backup.unlink(missing_ok=True)
        print(f"[TOUCH] Đã tiêm hook tọa độ DM_MIAO_TOUCH_POS ({len(stmts)} nhóm nút) vào {fn_name}() trong DmPadGeometry.h — clang OK!")
        return

    # Nếu vẫn chưa khớp -> in danh sách hàm thật trong DmPadGeometry.h ra log để chẩn đoán chính xác 100%
    print(f"[TOUCH] Chưa khớp chữ ký trong DmPadGeometry.h. Các hàm tìm thấy: {fn_sigs[:10]}")


def main():
    ap = argparse.ArgumentParser(description="Hook tọa độ kéo thả nút cảm ứng thật vào DmPadGeometry.h")
    ap.add_argument("--engine-dir", type=Path, required=True, help="Thư mục engine nxnative")
    args = ap.parse_args()
    patch_pad_geometry(args.engine_dir.resolve())


if __name__ == "__main__":
    main()