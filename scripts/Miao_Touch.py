#!/usr/bin/env python3
"""
miao_touch.py (v2.1) — Tinh gọn cho EA SPORTS FC 27 iOS trên nền NX2Apple:
  - BỎ HOÀN TOÀN nút "Sửa nút" đè lên cụm - / + (dùng chính nút Bánh răng & trình kéo thả
    bố cục gốc ios-touch-controls-layout cực mượt của NX2Apple).
  - Chỉ gắn bộ đổi nhãn nút đá bóng tiếng Việt (Sút / Chuyền / Chọc / Tạt / Chạy / Che / Cứa / Đổi)
    khi bật DM_MIAO_VN_BUTTONS=1 trực tiếp vào DmGamepad.m (fail-open an toàn nếu không khớp).
"""

import argparse
import re
from pathlib import Path


VN_LABEL_HELPER_OBJC = r'''
// === MIAO VN FOOTBALL BUTTON LABELS (v2.1 — dùng chung trình chỉnh nút Bánh răng gốc của NX2Apple) ===
#import <stdlib.h>
#import <string.h>

static inline NSString *miao_vn_btn_label(NSString *raw) {
    const char *v = getenv("DM_MIAO_VN_BUTTONS");
    if ((v && strcmp(v, "0") == 0) || !raw) return raw;
    if ([raw isEqualToString:@"A"])  return @"Sút";
    if ([raw isEqualToString:@"B"])  return @"Chuyền";
    if ([raw isEqualToString:@"X"])  return @"Chọc";
    if ([raw isEqualToString:@"Y"])  return @"Tạt";
    if ([raw isEqualToString:@"ZR"]) return @"Chạy";
    if ([raw isEqualToString:@"ZL"]) return @"Che";
    if ([raw isEqualToString:@"R"])  return @"Cứa";
    if ([raw isEqualToString:@"L"])  return @"Đổi";
    return raw;
}
'''


def patch_touch_controls(engine_dir: Path) -> None:
    ios_src = engine_dir / "dm/ios/Sources"
    if not ios_src.is_dir():
        print(f"[TOUCH] Không tìm thấy {ios_src} — bỏ qua.")
        return

    gp = ios_src / "DmGamepad.m"
    if not gp.is_file():
        print("[TOUCH] Không thấy DmGamepad.m — giữ nguyên trình chỉnh nút Bánh răng gốc của NX2Apple.")
        return

    src = gp.read_text(encoding="utf-8", errors="ignore")
    if "miao_vn_btn_label" in src:
        print("[TOUCH] DmGamepad.m đã có nhãn nút tiếng Việt v2.1.")
        return

    # Chỉ thay thế an toàn tại các chỗ vẽ chữ NSString @"A"/@"B"/@"X"/@"Y" (tránh đụng key cấu hình)
    # Tìm mẫu drawAtPoint / drawInRect / attributedString / label.text = ... nếu có
    m_draw = re.search(
        r"(\[([A-Za-z_]\w*)\s+draw(?:AtPoint|InRect):)",
        src,
    )
    if not m_draw:
        print("[TOUCH] DmGamepad.m dùng bộ vẽ riêng — giữ nguyên nút Bánh răng gốc của NX2Apple để build sạch.")
        return

    var_name = m_draw.group(2)
    # Chỉ bọc nếu tên biến gợi ý là chuỗi nhãn (label / title / text / str / s / name)
    if not re.search(r"(?:lbl|label|title|text|str|name|^s$)", var_name, re.I):
        print(f"[TOUCH] Biến vẽ chữ '{var_name}' không chắc là nhãn nút — giữ nguyên nút Bánh răng gốc.")
        return

    patched = src[: m_draw.start()] + f"[miao_vn_btn_label({var_name}) " + m_draw.group(1)[len(var_name) + 2 :] + src[m_draw.end() :]
    # Chèn helper sau dòng #import cuối cùng ở đầu file
    m_imp = None
    for m in re.finditer(r"^[ \t]*#(?:import|include)[ \t]+[^\n]+\n", patched[:4000], flags=re.MULTILINE):
        m_imp = m
    if m_imp:
        patched = patched[: m_imp.end()] + VN_LABEL_HELPER_OBJC + "\n" + patched[m_imp.end() :]
    else:
        patched = VN_LABEL_HELPER_OBJC + "\n" + patched

    gp.write_text(patched, encoding="utf-8")
    print(f"[TOUCH] Đã gắn nhãn nút đá bóng tiếng Việt v2.1 vào DmGamepad.m (giữ nguyên nút Bánh răng gốc).")


def main():
    ap = argparse.ArgumentParser(description="Gắn nhãn nút tiếng Việt gọn sạch vào DmGamepad.m")
    ap.add_argument("--engine-dir", type=Path, required=True, help="Thư mục engine nxnative")
    args = ap.parse_args()
    patch_touch_controls(args.engine_dir.resolve())


if __name__ == "__main__":
    main()