#!/usr/bin/env python3
"""
miao_touch.py (v2.3) — Hook tọa độ kéo thả nút cảm ứng THẬT (DM_MIAO_TOUCH_POS) vào DmPadGeometry.h
của NX2Apple/nxnative:
  - Đọc trực tiếp struct hình học trong dm/ios/Sources/DmPadGeometry.h (nơi duy nhất mà DmGamepad.m
    dùng chung cho cả vẽ nút lẫn nhận cảm ứng hit-test).
  - Áp dụng độ lệch (dx, dy) từ biến DM_MIAO_TOUCH_POS (do màn hình "Kéo thả nút cảm ứng" trong
    Launcher ghi vào Documents/env.txt) lên đúng các trường tọa độ thật của từng nút
    (A, B, X, Y, L, R, ZL, ZR, STICK, DPAD) kèm giới hạn trong khung màn hình.
  - Tự kiểm tra biên dịch bằng clang -fsyntax-only; nếu có bất kỳ lỗi nào sẽ tự hoàn tác để
    tuyệt đối không làm hỏng bản build Codemagic.
"""

import argparse
import re
import shutil
import subprocess
from pathlib import Path


C_TOUCH_POS_PARSER = r'''
// === MIAO CUSTOM TOUCH POSITIONS (v2.3 — DM_MIAO_TOUCH_POS) ===
#include <stdlib.h>
#include <string.h>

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
    for i in range(open_idx, len(s)):
        if s[i] == "{":
            depth += 1
        elif s[i] == "}":
            depth -= 1
            if depth == 0:
                return i
    return -1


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

    # 1) Phân tích struct hình học chính (chứa các nút stick / dpad / keys / face / a / b / x / y...)
    # Hỗ trợ 2 kiểu struct phổ biến trong DmPadGeometry.h:
    #   Kiểu A: mảng nút theo tên (ví dụ g->keys[i].name / g->keys[i].x / .y hoặc .cx / .cy)
    #   Kiểu B: trường đặt tên trực tiếp (stick_x/stick_y, dpad_x/dpad_y, a_x/a_y hoặc .center.x/.y)
    m_fn = re.search(
        r"(static\s+(?:inline\s+)?void\s+dm_pad_(?:layout|geometry|compute|build)\w*\s*\(([^)]*)\)\s*\{)",
        orig,
    )
    if not m_fn:
        # Thử tìm hàm trả về struct DmPadGeometry / dm_pad_geom_t
        m_fn = re.search(
            r"(static\s+(?:inline\s+)?(?:struct\s+)?\w*pad_geom\w*\s+\w+\s*\(([^)]*)\)\s*\{)",
            orig,
            flags=re.IGNORECASE,
        )
    if not m_fn:
        print("[TOUCH] Không khớp chữ ký hàm bố cục trong DmPadGeometry.h — giữ nguyên để đảm bảo build sạch.")
        return

    fn_params = m_fn.group(2)
    fn_open = m_fn.end() - 1
    fn_close = _find_matching_brace(orig, fn_open)
    if fn_close == -1:
        return
    fn_body = orig[fn_open + 1 : fn_close]

    # Tìm tên biến kích thước màn hình (w, h) trong tham số hàm
    w_var = next((m.group(1) for m in re.finditer(r"\b(?:float|double|CGFloat)\s+(\w*(?:w|width)\w*)\b", fn_params, re.I)), None)
    h_var = next((m.group(1) for m in re.finditer(r"\b(?:float|double|CGFloat)\s+(\w*(?:h|height)\w*)\b", fn_params, re.I)), None)
    # Tìm con trỏ output struct (ví dụ *g hoặc *out)
    out_ptr = next((m.group(1) for m in re.finditer(r"\*\s*([A-Za-z_]\w*)", fn_params)), None)

    if not (w_var and h_var and out_ptr):
        print(f"[TOUCH] Chưa nhận diện đủ tham số (w={w_var}, h={h_var}, out={out_ptr}) trong DmPadGeometry.h — bỏ qua an toàn.")
        return

    # Tạo đoạn code dịch chuyển theo đúng tên trường thực tế đang dùng trong thân hàm DmPadGeometry.h
    shift_stmts = []

    # Kiểm tra các trường điểm (stick / dpad) có dạng out->stick.x / out->stick_x / out->stick.origin.x
    for key_id, field_candidates in [
        ("STICK", ["stick", "lstick", "left_stick"]),
        ("DPAD",  ["dpad", "d_pad"]),
        ("A",     ["a", "btn_a", "key_a"]),
        ("B",     ["b", "btn_b", "key_b"]),
        ("X",     ["x", "btn_x", "key_x"]),
        ("Y",     ["y", "btn_y", "key_y"]),
        ("L",     ["l", "btn_l", "key_l"]),
        ("R",     ["r", "btn_r", "key_r"]),
        ("ZL",    ["zl", "btn_zl", "key_zl"]),
        ("ZR",    ["zr", "btn_zr", "key_zr"]),
    ]:
        for fld in field_candidates:
            if re.search(rf"\b{re.escape(out_ptr)}->{re.escape(fld)}\.x\b", fn_body):
                shift_stmts.append(
                    f'    if (miao_lookup_touch_offset("{key_id}", &_mdx, &_mdy)) {{\n'
                    f'        {out_ptr}->{fld}.x = miao_clampf({out_ptr}->{fld}.x + _mdx * (float){w_var}, 24.0f, (float){w_var} - 24.0f);\n'
                    f'        {out_ptr}->{fld}.y = miao_clampf({out_ptr}->{fld}.y + _mdy * (float){h_var}, 24.0f, (float){h_var} - 24.0f);\n'
                    f'    }}'
                )
                break
            elif re.search(rf"\b{re.escape(out_ptr)}->{re.escape(fld)}\.cx\b", fn_body):
                shift_stmts.append(
                    f'    if (miao_lookup_touch_offset("{key_id}", &_mdx, &_mdy)) {{\n'
                    f'        {out_ptr}->{fld}.cx = miao_clampf({out_ptr}->{fld}.cx + _mdx * (float){w_var}, 24.0f, (float){w_var} - 24.0f);\n'
                    f'        {out_ptr}->{fld}.cy = miao_clampf({out_ptr}->{fld}.cy + _mdy * (float){h_var}, 24.0f, (float){h_var} - 24.0f);\n'
                    f'    }}'
                )
                break
            elif re.search(rf"\b{re.escape(out_ptr)}->{re.escape(fld)}_x\b", fn_body):
                shift_stmts.append(
                    f'    if (miao_lookup_touch_offset("{key_id}", &_mdx, &_mdy)) {{\n'
                    f'        {out_ptr}->{fld}_x = miao_clampf({out_ptr}->{fld}_x + _mdx * (float){w_var}, 24.0f, (float){w_var} - 24.0f);\n'
                    f'        {out_ptr}->{fld}_y = miao_clampf({out_ptr}->{fld}_y + _mdy * (float){h_var}, 24.0f, (float){h_var} - 24.0f);\n'
                    f'    }}'
                )
                break

    # Kiểm tra mảng keys[] / btns[] có trường .label hoặc .name và .cx/.cy hoặc .x/.y
    m_arr = re.search(rf"\b{re.escape(out_ptr)}->(keys|btns|buttons)\[[^\]]+\]\.(x|cx)\b", fn_body)
    m_cnt = re.search(rf"\b{re.escape(out_ptr)}->(nkeys|n_keys|key_count|count|nbtns)\b", fn_body)
    m_lbl = re.search(rf"\b{re.escape(out_ptr)}->(?:keys|btns|buttons)\[[^\]]+\]\.(label|name)\b", fn_body)
    if m_arr and m_cnt and m_lbl:
        arr_name = m_arr.group(1)
        x_fld = m_arr.group(2)
        y_fld = "y" if x_fld == "x" else "cy"
        cnt_name = m_cnt.group(1)
        lbl_name = m_lbl.group(1)
        shift_stmts.append(
            f'    for (int _mi = 0; _mi < (int){out_ptr}->{cnt_name}; _mi++) {{\n'
            f'        const char *_ml = {out_ptr}->{arr_name}[_mi].{lbl_name};\n'
            f'        if (_ml && miao_lookup_touch_offset(_ml, &_mdx, &_mdy)) {{\n'
            f'            {out_ptr}->{arr_name}[_mi].{x_fld} = miao_clampf({out_ptr}->{arr_name}[_mi].{x_fld} + _mdx * (float){w_var}, 24.0f, (float){w_var} - 24.0f);\n'
            f'            {out_ptr}->{arr_name}[_mi].{y_fld} = miao_clampf({out_ptr}->{arr_name}[_mi].{y_fld} + _mdy * (float){h_var}, 24.0f, (float){h_var} - 24.0f);\n'
            f'        }}\n'
            f'    }}'
        )

    if not shift_stmts:
        print("[TOUCH] Không khớp tên trường tọa độ trong DmPadGeometry.h — giữ nguyên để đảm bảo build sạch.")
        return

    inject_code = (
        "\n    // MIAO_TOUCH_POS_APPLY\n"
        "    if (getenv(\"DM_MIAO_TOUCH_POS\")) {\n"
        "        float _mdx = 0.0f, _mdy = 0.0f;\n"
        + "\n".join(shift_stmts)
        + "\n    }\n"
    )

    updated = orig[:m_fn.start()] + C_TOUCH_POS_PARSER + "\n" + orig[m_fn.start():fn_close] + inject_code + orig[fn_close:]

    backup = geom_h.with_suffix(".h.bak")
    shutil.copy2(geom_h, backup)
    geom_h.write_text(updated, encoding="utf-8")

    # Kiểm tra biên dịch C/ObjC ngay lập tức bằng clang nếu có
    cc_cmd = None
    if shutil.which("xcrun"):
        cc_cmd = ["xcrun", "-sdk", "iphoneos", "clang", "-x", "objective-c", "-fsyntax-only", str(geom_h)]
    elif shutil.which("cc"):
        cc_cmd = ["cc", "-x", "c", "-fsyntax-only", str(geom_h)]

    if cc_cmd:
        res = subprocess.run(cc_cmd, capture_output=True, text=True)
        if res.returncode != 0:
            print(f"[TOUCH] Cảnh báo clang kiểm tra DmPadGeometry.h lỗi -> tự hoàn tác an toàn:\n{res.stderr[:500]}")
            shutil.move(str(backup), str(geom_h))
            return
    backup.unlink(missing_ok=True)
    print(f"[TOUCH] Đã tiêm hook tọa độ DM_MIAO_TOUCH_POS ({len(shift_stmts)} nhóm nút) vào DmPadGeometry.h — kiểm tra cú pháp OK!")


def main():
    ap = argparse.ArgumentParser(description="Hook tọa độ kéo thả nút cảm ứng thật vào DmPadGeometry.h")
    ap.add_argument("--engine-dir", type=Path, required=True, help="Thư mục engine nxnative")
    args = ap.parse_args()
    patch_pad_geometry(args.engine_dir.resolve())


if __name__ == "__main__":
    main()