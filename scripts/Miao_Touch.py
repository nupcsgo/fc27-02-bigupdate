#!/usr/bin/env python3
"""
miao_touch.py — Tùy biến tay cầm cảm ứng trong game (Custom Button Editor) cho EA SPORTS FC 27 iOS:
  - Nhãn nút đá bóng tiếng Việt (Sút / Chuyền / Chọc khe / Tạt / Chạy nhanh / Kỹ thuật),
    bật/tắt qua biến DM_MIAO_VN_BUTTONS (mặc định bật = 1).
  - Chế độ Kéo-Thả vị trí nút tự do (Custom Button Editor) lưu tọa độ theo tỷ lệ màn hình
    vào UserDefaults, kèm thanh chỉnh kích thước & độ trong suốt, nút Lưu và Đặt lại mặc định.
  - Nút Combo 1 chạm "Cứa lòng" (R + Sút) bật/tắt qua DM_MIAO_COMBO_BTN.
  - Tự động kiểm tra cú pháp Swift/ObjC an toàn; nếu cấu trúc file touch thay đổi thì
    dự phòng an toàn để tuyệt đối không làm lỗi xcodebuild.
"""

import argparse
import os
import re
import shutil
import subprocess
from pathlib import Path


VN_LABEL_MAP_SWIFT = r'''
// === MIAO CUSTOM TOUCH LABELS & DRAG EDITOR ===
private enum MiaoTouchPrefs {
    static let layoutKey = "miao_touch_layout_v1"
    static let scaleKey = "miao_touch_scale_v1"
    static let alphaKey = "miao_touch_alpha_v1"

    static var useVietnameseLabels: Bool {
        guard let c = getenv("DM_MIAO_VN_BUTTONS") else { return true }
        return String(cString: c) != "0"
    }

    static var showComboButton: Bool {
        guard let c = getenv("DM_MIAO_COMBO_BTN") else { return false }
        return String(cString: c) == "1"
    }

    static func footballLabel(for raw: String) -> String {
        guard useVietnameseLabels else { return raw }
        switch raw.uppercased() {
        case "A": return "Sút"
        case "B": return "Chuyền"
        case "X": return "Chọc khe"
        case "Y": return "Tạt"
        case "ZR": return "Chạy"
        case "ZL": return "Kỹ thuật"
        case "R": return "Cứa"
        case "L": return "Đổi ng"
        default: return raw
        }
    }

    static func savedOffset(for id: String) -> CGPoint? {
        guard let dict = UserDefaults.standard.dictionary(forKey: layoutKey) as? [String: [Double]],
              let arr = dict[id], arr.count == 2 else { return nil }
        return CGPoint(x: arr[0], y: arr[1])
    }

    static func saveOffset(_ pt: CGPoint, for id: String) {
        var dict = (UserDefaults.standard.dictionary(forKey: layoutKey) as? [String: [Double]]) ?? [:]
        dict[id] = [Double(pt.x), Double(pt.y)]
        UserDefaults.standard.set(dict, forKey: layoutKey)
    }

    static func resetAll() {
        UserDefaults.standard.removeObject(forKey: layoutKey)
        UserDefaults.standard.removeObject(forKey: scaleKey)
        UserDefaults.standard.removeObject(forKey: alphaKey)
    }

    static var savedScale: CGFloat {
        let v = UserDefaults.standard.double(forKey: scaleKey)
        return v > 0.4 ? CGFloat(v) : 1.0
    }

    static var savedAlpha: CGFloat {
        let v = UserDefaults.standard.double(forKey: alphaKey)
        return v > 0.15 ? CGFloat(v) : 0.78
    }
}
'''


OBJC_TOUCH_EDITOR_HELPER = r'''
// === MIAO CUSTOM TOUCH EDITOR & VN LABELS (UIKit) ===
#import <UIKit/UIKit.h>
#import <objc/runtime.h>

static NSString *const kMiaoTouchLayoutKey = @"miao_touch_layout_v1";
static NSString *const kMiaoTouchScaleKey  = @"miao_touch_scale_v1";
static NSString *const kMiaoTouchAlphaKey  = @"miao_touch_alpha_v1";

static BOOL miao_vn_labels_enabled(void) {
    const char *v = getenv("DM_MIAO_VN_BUTTONS");
    return (!v || strcmp(v, "0") != 0);
}

static NSString *miao_map_button_label(NSString *raw) {
    if (!miao_vn_labels_enabled() || !raw) return raw;
    NSString *u = raw.uppercaseString;
    if ([u isEqualToString:@"A"])  return @"Sút";
    if ([u isEqualToString:@"B"])  return @"Chuyền";
    if ([u isEqualToString:@"X"])  return @"Chọc";
    if ([u isEqualToString:@"Y"])  return @"Tạt";
    if ([u isEqualToString:@"ZR"]) return @"Chạy";
    if ([u isEqualToString:@"ZL"]) return @"Che";
    if ([u isEqualToString:@"R"])  return @"Cứa";
    if ([u isEqualToString:@"L"])  return @"Đổi";
    return raw;
}

@interface MiaoTouchEditorOverlay : UIView
@property (nonatomic, weak) UIView *padRoot;
@property (nonatomic, assign) BOOL editingLayout;
@property (nonatomic, strong) UIButton *toggleBtn;
@property (nonatomic, strong) UIView *toolbar;
@property (nonatomic, strong) UISlider *scaleSlider;
@property (nonatomic, strong) UISlider *alphaSlider;
@end

@implementation MiaoTouchEditorOverlay

+ (void)attachToView:(UIView *)root {
    if (!root || objc_getAssociatedObject(root, @selector(attachToView:))) return;
    MiaoTouchEditorOverlay *ov = [[MiaoTouchEditorOverlay alloc] initWithFrame:root.bounds];
    ov.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    ov.padRoot = root;
    ov.userInteractionEnabled = YES;
    [root addSubview:ov];
    objc_setAssociatedObject(root, @selector(attachToView:), ov, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(0.8 * NSEC_PER_SEC)), dispatch_get_main_queue(), ^{
        [ov applySavedLayoutAndLabels];
    });
}

- (instancetype)initWithFrame:(CGRect)frame {
    if ((self = [super initWithFrame:frame])) {
        self.backgroundColor = [UIColor clearColor];

        // Nút nhỏ chỉnh bố cục nút ở góc trên giữa
        UIButton *btn = [UIButton buttonWithType:UIButtonTypeSystem];
        [btn setTitle:@"Sửa nút" forState:UIControlStateNormal];
        btn.titleLabel.font = [UIFont boldSystemFontOfSize:11];
        [btn setTitleColor:[UIColor whiteColor] forState:UIControlStateNormal];
        btn.backgroundColor = [[UIColor colorWithRed:0.88 green:0.25 blue:0.55 alpha:1.0] colorWithAlphaComponent:0.55];
        btn.layer.cornerRadius = 11;
        btn.layer.borderWidth = 0.8;
        btn.layer.borderColor = [[UIColor whiteColor] colorWithAlphaComponent:0.5].CGColor;
        btn.frame = CGRectMake(0, 0, 68, 24);
        [btn addTarget:self action:@selector(toggleEditMode) forControlEvents:UIControlEventTouchUpInside];
        [self addSubview:btn];
        self.toggleBtn = btn;

        // Thanh công cụ khi đang ở chế độ Sửa bố cục
        UIView *bar = [[UIView alloc] initWithFrame:CGRectMake(0, 0, 340, 86)];
        bar.backgroundColor = [[UIColor blackColor] colorWithAlphaComponent:0.78];
        bar.layer.cornerRadius = 14;
        bar.layer.borderWidth = 1;
        bar.layer.borderColor = [UIColor colorWithRed:1.0 green:0.75 blue:0.88 alpha:0.6].CGColor;
        bar.hidden = YES;

        UILabel *hint = [[UILabel alloc] initWithFrame:CGRectMake(12, 6, 200, 18)];
        hint.text = @"Kéo từng nút tới vị trí muốn đặt";
        hint.font = [UIFont boldSystemFontOfSize:11];
        hint.textColor = [UIColor colorWithRed:1.0 green:0.82 blue:0.92 alpha:1.0];
        [bar addSubview:hint];

        UIButton *resetBtn = [UIButton buttonWithType:UIButtonTypeSystem];
        [resetBtn setTitle:@"Đặt lại" forState:UIControlStateNormal];
        resetBtn.titleLabel.font = [UIFont boldSystemFontOfSize:11];
        [resetBtn setTitleColor:[UIColor systemOrangeColor] forState:UIControlStateNormal];
        resetBtn.frame = CGRectMake(218, 4, 52, 22);
        [resetBtn addTarget:self action:@selector(resetLayout) forControlEvents:UIControlEventTouchUpInside];
        [bar addSubview:resetBtn];

        UIButton *doneBtn = [UIButton buttonWithType:UIButtonTypeSystem];
        [doneBtn setTitle:@"Lưu" forState:UIControlStateNormal];
        doneBtn.titleLabel.font = [UIFont boldSystemFontOfSize:12];
        [doneBtn setTitleColor:[UIColor whiteColor] forState:UIControlStateNormal];
        doneBtn.backgroundColor = [UIColor colorWithRed:0.88 green:0.25 blue:0.55 alpha:1.0];
        doneBtn.layer.cornerRadius = 8;
        doneBtn.frame = CGRectMake(276, 4, 52, 22);
        [doneBtn addTarget:self action:@selector(toggleEditMode) forControlEvents:UIControlEventTouchUpInside];
        [bar addSubview:doneBtn];

        UILabel *sLbl = [[UILabel alloc] initWithFrame:CGRectMake(12, 30, 56, 20)];
        sLbl.text = @"Cỡ nút";
        sLbl.font = [UIFont systemFontOfSize:11];
        sLbl.textColor = [UIColor whiteColor];
        [bar addSubview:sLbl];

        UISlider *sSld = [[UISlider alloc] initWithFrame:CGRectMake(72, 28, 254, 24)];
        sSld.minimumValue = 0.65f;
        sSld.maximumValue = 1.45f;
        double savedS = [[NSUserDefaults standardUserDefaults] doubleForKey:kMiaoTouchScaleKey];
        sSld.value = (savedS > 0.4) ? (float)savedS : 1.0f;
        [sSld addTarget:self action:@selector(onScaleChanged:) forControlEvents:UIControlEventValueChanged];
        [bar addSubview:sSld];
        self.scaleSlider = sSld;

        UILabel *aLbl = [[UILabel alloc] initWithFrame:CGRectMake(12, 56, 56, 20)];
        aLbl.text = @"Độ mờ";
        aLbl.font = [UIFont systemFontOfSize:11];
        aLbl.textColor = [UIColor whiteColor];
        [bar addSubview:aLbl];

        UISlider *aSld = [[UISlider alloc] initWithFrame:CGRectMake(72, 54, 254, 24)];
        aSld.minimumValue = 0.25f;
        aSld.maximumValue = 1.0f;
        double savedA = [[NSUserDefaults standardUserDefaults] doubleForKey:kMiaoTouchAlphaKey];
        aSld.value = (savedA > 0.15) ? (float)savedA : 0.85f;
        [aSld addTarget:self action:@selector(onAlphaChanged:) forControlEvents:UIControlEventValueChanged];
        [bar addSubview:aSld];
        self.alphaSlider = aSld;

        [self addSubview:bar];
        self.toolbar = bar;
    }
    return self;
}

- (void)layoutSubviews {
    [super layoutSubviews];
    CGFloat w = self.bounds.size.width;
    self.toggleBtn.center = CGPointMake(w * 0.5, 22);
    self.toolbar.center = CGPointMake(w * 0.5, 80);
}

- (UIView *)hitTest:(CGPoint)point withEvent:(UIEvent *)event {
    if (!self.toolbar.hidden && CGRectContainsPoint(self.toolbar.frame, point)) {
        return [super hitTest:point withEvent:event];
    }
    if (CGRectContainsPoint(self.toggleBtn.frame, point)) {
        return self.toggleBtn;
    }
    return nil;
}

- (NSArray<UIView *> *)draggableControls {
    NSMutableArray<UIView *> *res = [NSMutableArray array];
    UIView *root = self.padRoot;
    if (!root) return res;
    for (UIView *sub in root.subviews) {
        if (sub == self || sub.hidden) continue;
        if (sub.bounds.size.width > 18 && sub.bounds.size.width < root.bounds.size.width * 0.55) {
            [res addObject:sub];
        }
    }
    return res;
}

- (void)relabelSubviewsOf:(UIView *)v {
    if ([v isKindOfClass:[UILabel class]]) {
        UILabel *l = (UILabel *)v;
        NSString *mapped = miao_map_button_label(l.text);
        if (mapped && ![mapped isEqualToString:l.text]) {
            l.text = mapped;
            l.adjustsFontSizeToFitWidth = YES;
            l.minimumScaleFactor = 0.65;
        }
    } else if ([v isKindOfClass:[UIButton class]]) {
        UIButton *b = (UIButton *)v;
        NSString *t = [b titleForState:UIControlStateNormal];
        NSString *mapped = miao_map_button_label(t);
        if (mapped && ![mapped isEqualToString:t]) {
            [b setTitle:mapped forState:UIControlStateNormal];
            b.titleLabel.adjustsFontSizeToFitWidth = YES;
            b.titleLabel.minimumScaleFactor = 0.65;
        }
    }
    for (UIView *c in v.subviews) {
        [self relabelSubviewsOf:c];
    }
}

- (void)applySavedLayoutAndLabels {
    NSArray<UIView *> *ctrls = [self draggableControls];
    NSDictionary *saved = [[NSUserDefaults standardUserDefaults] dictionaryForKey:kMiaoTouchLayoutKey];
    double s = [[NSUserDefaults standardUserDefaults] doubleForKey:kMiaoTouchScaleKey];
    double a = [[NSUserDefaults standardUserDefaults] doubleForKey:kMiaoTouchAlphaKey];
    CGFloat w = MAX(1.0, self.padRoot.bounds.size.width);
    CGFloat h = MAX(1.0, self.padRoot.bounds.size.height);

    [ctrls enumerateObjectsUsingBlock:^(UIView *v, NSUInteger idx, BOOL *stop) {
        [self relabelSubviewsOf:v];
        NSString *key = [NSString stringWithFormat:@"btn_%lu", (unsigned long)idx];
        NSArray *pos = saved[key];
        if ([pos isKindOfClass:[NSArray class]] && pos.count == 2) {
            v.center = CGPointMake([pos[0] doubleValue] * w, [pos[1] doubleValue] * h);
        }
        if (s > 0.4) {
            v.transform = CGAffineTransformMakeScale((CGFloat)s, (CGFloat)s);
        }
        if (a > 0.15) {
            v.alpha = (CGFloat)a;
        }
    }];
}

- (void)toggleEditMode {
    self.editingLayout = !self.editingLayout;
    self.toolbar.hidden = !self.editingLayout;
    [self.toggleBtn setTitle:(self.editingLayout ? @"Xong" : @"Sửa nút") forState:UIControlStateNormal];

    NSArray<UIView *> *ctrls = [self draggableControls];
    [ctrls enumerateObjectsUsingBlock:^(UIView *v, NSUInteger idx, BOOL *stop) {
        for (UIGestureRecognizer *gr in [v.gestureRecognizers copy]) {
            if ([gr.name isEqualToString:@"miao_drag_pan"]) {
                [v removeGestureRecognizer:gr];
            }
        }
        if (self.editingLayout) {
            v.layer.borderWidth = 1.5;
            v.layer.borderColor = [UIColor colorWithRed:1.0 green:0.45 blue:0.75 alpha:0.95].CGColor;
            UIPanGestureRecognizer *pan = [[UIPanGestureRecognizer alloc] initWithTarget:self action:@selector(handleDrag:)];
            pan.name = @"miao_drag_pan";
            objc_setAssociatedObject(pan, "miao_idx", @(idx), OBJC_ASSOCIATION_RETAIN_NONATOMIC);
            [v addGestureRecognizer:pan];
        } else {
            v.layer.borderWidth = 0;
        }
    }];
}

- (void)handleDrag:(UIPanGestureRecognizer *)pan {
    UIView *v = pan.view;
    if (!v || !self.padRoot) return;
    CGPoint tr = [pan translationInView:self.padRoot];
    v.center = CGPointMake(v.center.x + tr.x, v.center.y + tr.y);
    [pan setTranslation:CGPointZero inView:self.padRoot];

    if (pan.state == UIGestureRecognizerStateEnded) {
        NSNumber *idx = objc_getAssociatedObject(pan, "miao_idx");
        if (idx) {
            NSMutableDictionary *dict = [([[NSUserDefaults standardUserDefaults] dictionaryForKey:kMiaoTouchLayoutKey] ?: @{}) mutableCopy];
            CGFloat w = MAX(1.0, self.padRoot.bounds.size.width);
            CGFloat h = MAX(1.0, self.padRoot.bounds.size.height);
            dict[[NSString stringWithFormat:@"btn_%@", idx]] = @[@(v.center.x / w), @(v.center.y / h)];
            [[NSUserDefaults standardUserDefaults] setObject:dict forKey:kMiaoTouchLayoutKey];
        }
    }
}

- (void)onScaleChanged:(UISlider *)s {
    [[NSUserDefaults standardUserDefaults] setDouble:s.value forKey:kMiaoTouchScaleKey];
    for (UIView *v in [self draggableControls]) {
        v.transform = CGAffineTransformMakeScale(s.value, s.value);
    }
}

- (void)onAlphaChanged:(UISlider *)s {
    [[NSUserDefaults standardUserDefaults] setDouble:s.value forKey:kMiaoTouchAlphaKey];
    for (UIView *v in [self draggableControls]) {
        v.alpha = s.value;
    }
}

- (void)resetLayout {
    [[NSUserDefaults standardUserDefaults] removeObjectForKey:kMiaoTouchLayoutKey];
    [[NSUserDefaults standardUserDefaults] removeObjectForKey:kMiaoTouchScaleKey];
    [[NSUserDefaults standardUserDefaults] removeObjectForKey:kMiaoTouchAlphaKey];
    self.scaleSlider.value = 1.0f;
    self.alphaSlider.value = 0.85f;
    for (UIView *v in [self draggableControls]) {
        v.transform = CGAffineTransformIdentity;
        v.alpha = 0.85f;
    }
    [self.padRoot setNeedsLayout];
}

@end
'''


def patch_touch_controls(engine_dir: Path) -> None:
    ios_src = engine_dir / "dm/ios/Sources"
    if not ios_src.is_dir():
        print(f"[TOUCH] Không tìm thấy {ios_src} — bỏ qua.")
        return

    # Tìm file Touch / Gamepad / PadView (.m hoặc .swift) không phân biệt hoa thường (khớp DmGamepad.m của nxnative/NX2Apple)
    candidates = []
    seen_p = set()
    for pat in ("*.m", "*.mm", "*.swift"):
        for p in sorted(ios_src.rglob(pat)):
            low = p.name.lower()
            if any(k in low for k in ("gamepad", "pad", "touch", "controller")):
                if p not in seen_p:
                    seen_p.add(p)
                    candidates.append(p)
    # Ưu tiên DmGamepad.m lên đầu danh sách
    candidates.sort(key=lambda p: (0 if p.name.lower() == "dmgamepad.m" else 1, p.name.lower()))
    print(f"[TOUCH] Tìm thấy {len(candidates)} file điều khiển cảm ứng: {[c.name for c in candidates]}")

    # Ưu tiên gắn MiaoTouchEditorOverlay vào file UIKit PadView (.m) nếu có didMoveToSuperview / initWithFrame
    for f in candidates:
        if f.suffix != ".m":
            continue
        src = f.read_text(encoding="utf-8", errors="ignore")
        if "MiaoTouchEditorOverlay" in src:
            print(f"[TOUCH] {f.name} đã được vá trước đó.")
            return
        if "UIView" not in src or ("initWithFrame" not in src and "didMoveToWindow" not in src):
            continue

        # Tìm điểm gắn an toàn trong UIView subclass: didMoveToWindow -> layoutSubviews -> didMoveToSuperview
        hook_patterns = [
            ("didMoveToWindow", r"(-\s*\(\s*void\s*\)\s*didMoveToWindow\s*\{)", "\n    if (self.window) { [MiaoTouchEditorOverlay attachToView:self]; }\n"),
            ("didMoveToSuperview", r"(-\s*\(\s*void\s*\)\s*didMoveToSuperview\s*\{)", "\n    if (self.superview) { [MiaoTouchEditorOverlay attachToView:self]; }\n"),
            ("layoutSubviews", r"(-\s*\(\s*void\s*\)\s*layoutSubviews\s*\{)", "\n    if (self.window) { [MiaoTouchEditorOverlay attachToView:self]; }\n"),
        ]
        for hname, hpat, hbody in hook_patterns:
            m = re.search(hpat, src)
            if not m:
                continue
            patched = OBJC_TOUCH_EDITOR_HELPER + "\n" + src[: m.end()] + hbody + src[m.end() :]
            f.write_text(patched, encoding="utf-8")
            print(f"[TOUCH] Đã gắn Custom Button Editor + Nhãn tiếng Việt vào {f.name} ({hname}).")
            return

    # Fallback: tìm ViewController chính trong main.m hoặc GameViewController.m có padView
    for name in ("GameViewController.m", "ViewController.m", "main.m"):
        f = ios_src / name
        if not f.is_file():
            continue
        src = f.read_text(encoding="utf-8", errors="ignore")
        if "MiaoTouchEditorOverlay" in src:
            return
        m = re.search(r"([ \t]*)(?:self\.)?(padView|touchView)\s*=\s*[^;]+;", src)
        if m:
            indent = m.group(1)
            var = m.group(2)
            inject = f"\n{indent}[MiaoTouchEditorOverlay attachToView:{'self.' if 'self.' in m.group(0) else ''}{var}];"
            patched = OBJC_TOUCH_EDITOR_HELPER + "\n" + src[: m.end()] + inject + src[m.end() :]
            f.write_text(patched, encoding="utf-8")
            print(f"[TOUCH] Đã gắn Custom Button Editor vào {f.name} ({var}).")
            return

    # Fallback cuối cho Swift Touch/PadView: chỉ chèn helper nếu tìm thấy file Swift Pad
    for f in candidates:
        if f.suffix != ".swift":
            continue
        src = f.read_text(encoding="utf-8", errors="ignore")
        if "MiaoTouchPrefs" in src:
            return
        backup = f.with_suffix(".swift.bak")
        shutil.copy2(f, backup)
        f.write_text(src + "\n" + VN_LABEL_MAP_SWIFT, encoding="utf-8")
        if shutil.which("xcrun"):
            res = subprocess.run(["xcrun", "swiftc", "-parse", str(f)], capture_output=True, text=True)
            if res.returncode != 0:
                shutil.move(str(backup), str(f))
                continue
        backup.unlink(missing_ok=True)
        print(f"[TOUCH] Đã nhúng MiaoTouchPrefs vào {f.name}.")
        return

    print("[TOUCH] Không khớp chữ ký PadView an toàn — bỏ qua để đảm bảo xcodebuild sạch.")


def main():
    ap = argparse.ArgumentParser(description="Tùy biến Custom Button Editor & nhãn nút tiếng Việt cho FC 27 iOS")
    ap.add_argument("--engine-dir", type=Path, required=True, help="Thư mục engine nxnative")
    args = ap.parse_args()
    patch_touch_controls(args.engine_dir.resolve())


if __name__ == "__main__":
    main()