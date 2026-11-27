#!/usr/bin/env python3
"""
miao_launcher.py — Đại tu Glass Launcher v2 cho EA SPORTS FC 27 iOS:
  - Ảnh nền toàn màn hình phủ cả 2 cột trái & phải + 100% ô cài đặt kính mờ trong suốt
  - Thẻ Floating Credit "Port by miaomiaocutene" + icon mèo hồng (không đè chữ, mờ gọn khi cuộn)
  - Việt hóa 100% settings.tsv, tên nhóm, mô tả và nút "Chơi ngay"
  - 3 Preset cấu hình theo dòng máy (giữ MetalFX trên A16 để tránh đen màn hình)
  - Đèn báo trạng thái romfs.img + nút Đặt lại Save an toàn (tắt tự động chép Squad gây crash)
  - Hệ thống kích hoạt Email qua Supabase (1 Email = 1 Máy) + nút nhỏ "Bỏ qua (Chơi thử 10 phút)"
    kèm dòng báo "Bạn đang chơi bản dùng thử của miaomiaocutene..." và khóa màn hình khi hết 10 phút
"""

import argparse
import re
import shutil
import subprocess
from pathlib import Path


# Bản dịch 100% tên nhóm và các biến cài đặt trong settings.tsv
SECTION_VI = {
    "Game": "Trò chơi",
    "Display": "Hiển thị",
    "Graphics": "Đồ họa",
    "Video": "Hiển thị",
    "Audio": "Âm thanh",
    "Sound": "Âm thanh",
    "Controls": "Điều khiển",
    "Controller": "Điều khiển",
    "Touch": "Cảm ứng",
    "Input": "Điều khiển",
    "Performance": "Hiệu năng",
    "Advanced": "Nâng cao",
    "Debug": "Nâng cao",
    "System": "Hệ thống",
}

VAR_VI = {
    "DM_NVN_TEX_MIP_SKIP": (
        "0=Gốc (Sắc nét),1=Giảm 1 bậc (Mát máy),2=Thấp (Tiết kiệm RAM)",
        None,
        "Chất lượng vân bề mặt (Texture)",
        "Giảm bậc mip texture để tiết kiệm RAM và giảm nóng máy.",
    ),
    "DM_FPS_TARGET": (
        "30=30 fps (Mát máy),60=60 fps (Mượt)",
        "60",
        "Tốc độ khung hình (FPS)",
        "Chọn 30 fps cho máy dưới 15 Pro nếu máy nóng hoặc rè tiếng.",
    ),
    "DM_FRAMEGEN": (
        None,
        None,
        "Tạo khung hình (Frame Gen)",
        "Nội suy thêm khung hình từ 30 lên 60 fps bằng MetalFX (tốn thêm GPU).",
    ),
    "DM_OPMODE": (
        "1=Docked (1080p),0=Handheld (720p)",
        "0",
        "Chế độ hiển thị (Độ phân giải)",
        "Handheld 720p mượt và mát máy hơn; Docked 1080p nét hơn cho máy mạnh.",
    ),
    "DM_PRESENT_UPSCALE": (
        "metalfx=MetalFX (Khuyên dùng),off=Standard (Dễ đen trên A16)",
        "metalfx",
        "Nâng nét (Upscaling)",
        "Giữ MetalFX trên iPhone 14 Pro / A16 để tránh lỗi đen màn hình.",
    ),
    "DM_NVN_ANISO": (
        "0=Mặc định,16=Aniso 16x",
        "16",
        "Lọc mặt cỏ (Aniso 16x)",
        "Giúp mặt cỏ và vạch vôi nhìn chéo sắc nét hơn.",
    ),
    "DM_LANG": (
        None,
        None,
        "Ngôn ngữ gốc của game",
        "Giữ en-GB để khớp trọn vẹn gói Việt hóa 1.8d.310c.",
    ),
    "DM_PICTURE_FIT": (
        "fit=Vừa khung (16:9),fill=Tràn viền",
        None,
        "Tỷ lệ khung hình",
        "Hiển thị vừa màn hình 16:9 hoặc phóng tràn viền.",
    ),
    "DM_ROTATION": (
        None,
        None,
        "Xoay màn hình",
        "Tự động xoay ngang hoặc khóa cố định hướng màn hình.",
    ),
    "DM_SHOW_FPS": (
        None,
        None,
        "Hiện bộ đếm FPS",
        "Hiển thị số khung hình/giây ở góc màn hình khi chơi.",
    ),
    "DM_AUDIO_MIX": (
        None,
        None,
        "Trộn âm thanh nền",
        "Cho phép nghe nhạc/Discord song song khi đang đá.",
    ),
    "DM_TOUCH_HAPTICS": (
        None,
        None,
        "Rung nhẹ khi chạm nút",
        "Phản hồi rung Taptic khi bấm nút cảm ứng.",
    ),
    "DM_TOUCH_SIZE": (
        "small=Nhỏ,medium=Vừa,large=Lớn",
        None,
        "Kích cỡ tay cầm ảo",
        "Điều chỉnh kích thước cụm nút cảm ứng trên màn hình.",
    ),
    "DM_TOUCH_STICK": (
        None,
        None,
        "Vị trí cần analog trái",
        "Đặt cần di chuyển ở góc thấp hoặc cao hơn cho dễ cầm.",
    ),
    "DM_RUMBLE": (
        None,
        None,
        "Rung tay cầm",
        "Bật/tắt rung khi va chạm, sút trúng cột dọc.",
    ),
    "DM_RUMBLE_GAIN": (
        None,
        None,
        "Cường độ rung",
        "Tăng hoặc giảm độ mạnh của phản hồi rung.",
    ),
    "DM_RUMBLE_MIN": (
        None,
        None,
        "Ngưỡng rung tối thiểu",
        "Bỏ qua các rung quá nhẹ.",
    ),
    "DM_PAD_PRESS_TO_JOIN": (
        None,
        None,
        "Bấm nút để nhận tay cầm phụ",
        "Dùng khi kết nối nhiều tay cầm Bluetooth cùng lúc.",
    ),
    "DM_PRESENT_SNAP": (
        None,
        None,
        "Chụp khung hình xuất (Nâng cao)",
        "Tắt mặc định để tối ưu hiệu năng.",
    ),
    "DM_PSO_MTL4": (
        None,
        None,
        "Biên dịch Metal 4 (Nâng cao)",
        "Tắt trên máy dưới 15 Pro để tránh tụt RAM và lỗi shader.",
    ),
    "DM_PSO_PREBUILD": (
        None,
        None,
        "Nạp trước shader (Prebuild)",
        "Giúp giảm khựng khi lần đầu vào sân vận động.",
    ),
    "DM_NVN_ENC_THREAD": (
        None,
        None,
        "Luồng mã hóa Metal riêng",
        "Tăng FPS trên đa nhân; giữ bật mặc định.",
    ),
    "DM_NVN_PREFETCH": (
        None,
        None,
        "Tải trước thư viện shader",
        "Giảm giật cục lúc chuyển cảnh trong trận.",
    ),
    "DM_FPS_HOLD": (
        None,
        None,
        "Giữ nhịp khung hình (FPS Hold)",
        "Giữ nhịp hiển thị đều, hạn chế giật hình.",
    ),
    "DM_METAL_HUD": (
        None,
        None,
        "Hiện bảng thông số Metal HUD",
        "Hiển thị thông số GPU/RAM chi tiết của Apple.",
    ),
}


def patch_settings_tsv(engine_dir: Path) -> None:
    tsv = engine_dir / "dm/games/settings.tsv"
    if not tsv.is_file():
        print(f"[LAUNCHER] Cảnh báo: không tìm thấy {tsv}")
        return

    lines = tsv.read_text(encoding="utf-8").splitlines()
    out = []
    seen = set()
    valid_sections = []

    for ln in lines:
        if not ln.strip() or ln.lstrip().startswith("#"):
            out.append(ln)
            continue
        parts = ln.split("\t")
        var = parts[0].strip()
        seen.add(var)

        if len(parts) >= 8:
            # GIỮ NGUYÊN mã nhóm (cột 5) để dm/games/settings.py kiểm duyệt hợp lệ 100%
            sec = parts[5].strip()
            if sec and sec not in valid_sections:
                valid_sections.append(sec)

            # Mở DM_NVN_ANISO cho cả iOS
            if var == "DM_NVN_ANISO":
                parts[4] = "gfxapi:nvn"

            if var in VAR_VI:
                choices_vi, default_vi, title_vi, desc_vi = VAR_VI[var]
                if choices_vi is not None:
                    parts[2] = choices_vi
                if default_vi is not None:
                    parts[3] = default_vi
                parts[6] = title_vi
                parts[7] = desc_vi

            out.append("\t".join(parts))
        else:
            out.append(ln)

    # Chọn đúng mã nhóm hợp lệ có sẵn trong settings.tsv (tuyệt đối không gây lỗi unknown section)
    game_sec = next(
        (s for s in valid_sections if s.lower() in ("game", "display", "graphics", "video")),
        valid_sections[0] if valid_sections else "game",
    )
    ctrl_sec = next(
        (s for s in valid_sections if s.lower() in ("controls", "controller", "input", "touch")),
        game_sec,
    )

    # Thêm các mục độc quyền của miaomiaocutene
    if "DM_MIAO_PRESET" not in seen:
        out.insert(
            1 if out and out[0].startswith("#") else 0,
            f"DM_MIAO_PRESET\tchoice\t"
            f"0=Tùy chỉnh thủ công,"
            f"1=Máy cũ / Mát máy (13P–14PM),"
            f"2=Cân bằng (15P / iPad M1–M2),"
            f"3=Đồ họa cao (16P+ / iPad M3–M4)"
            f"\t0\tplatform:ios\t{game_sec}\t"
            f"Cấu hình nhanh theo dòng máy\t"
            f"Tự động chỉnh độ phân giải, FPS, Aniso & Texture tối ưu (giữ MetalFX tránh đen màn hình).\tlevel=basic",
        )
    if "DM_NVN_ANISO" not in seen:
        out.append(
            f"DM_NVN_ANISO\tchoice\t0=Mặc định,16=Aniso 16x\t16\tgfxapi:nvn\t{game_sec}\t"
            f"Lọc mặt cỏ (Aniso 16x)\tGiúp mặt cỏ và vạch vôi nhìn chéo sắc nét hơn.\tlevel=basic"
        )
    if "DM_MIAO_COLOR" not in seen:
        out.append(
            f"DM_MIAO_COLOR\tchoice\t0=Mặc định (Gốc),1=Cỏ tươi sống động,2=Điện ảnh\t0\talways\t{game_sec}\t"
            f"Chỉnh màu\tmiaomiaochinhmau\tlevel=basic"
        )
    if "DM_MIAO_SHARP" not in seen:
        out.append(
            f"DM_MIAO_SHARP\tchoice\t0=Tắt,1=Nhẹ (Khuyên dùng),2=Sắc nét (CAS+)\t1\talways\t{game_sec}\t"
            f"Lọc làm nét (CAS)\tLàm nét mặt cỏ, số áo và khuôn mặt cầu thủ mà hầu như không tốn thêm FPS hay RAM.\tlevel=basic"
        )
    if "DM_MIAO_VN_BUTTONS" not in seen:
        out.append(
            f"DM_MIAO_VN_BUTTONS\ttoggle\t-\t1\tplatform:ios\t{ctrl_sec}\t"
            f"Nhãn nút đá bóng tiếng Việt\tĐổi A/B/X/Y/ZR sang Sút, Chuyền, Chọc, Tạt, Chạy.\tlevel=basic"
        )

    tsv.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"[LAUNCHER] Đã Việt hóa 100% {tsv} + thêm 3 Preset dòng máy, Chỉnh màu & Nhãn nút VN.")


def patch_main_m_presets(engine_dir: Path) -> None:
    """
    Áp đặt cấu hình DM_MIAO_PRESET (1=Máy cũ, 2=Cân bằng, 3=Đồ họa cao) và DM_FX_DIRECT=0 khi bật Chỉnh màu.
    Chỉ chèn vào BÊN TRONG thân hàm để tuyệt đối không gây lỗi biên dịch Objective-C.
    """
    main_m = engine_dir / "dm/ios/Sources/main.m"
    if not main_m.is_file():
        return
    src = main_m.read_text(encoding="utf-8")
    if "MIAO_PRESET_HOOK" in src:
        return

    hook_lines = [
        "// MIAO_PRESET_HOOK",
        "const char *_miao_p = getenv(\"DM_MIAO_PRESET\");",
        "if (_miao_p && strcmp(_miao_p, \"1\") == 0) {",
        "    setenv(\"DM_OPMODE\", \"0\", 1);",
        "    setenv(\"DM_FPS_TARGET\", \"30\", 1);",
        "    setenv(\"DM_PRESENT_UPSCALE\", \"metalfx\", 1);",
        "    setenv(\"DM_NVN_ANISO\", \"0\", 1);",
        "    setenv(\"DM_NVN_TEX_MIP_SKIP\", \"1\", 1);",
        "    setenv(\"DM_PSO_MTL4\", \"0\", 1);",
        "    setenv(\"DM_GUEST_FILE\", \"1\", 1);",
        "} else if (_miao_p && strcmp(_miao_p, \"2\") == 0) {",
        "    setenv(\"DM_OPMODE\", \"0\", 1);",
        "    setenv(\"DM_FPS_TARGET\", \"60\", 1);",
        "    setenv(\"DM_PRESENT_UPSCALE\", \"metalfx\", 1);",
        "    setenv(\"DM_NVN_ANISO\", \"16\", 1);",
        "    setenv(\"DM_NVN_TEX_MIP_SKIP\", \"0\", 1);",
        "} else if (_miao_p && strcmp(_miao_p, \"3\") == 0) {",
        "    setenv(\"DM_OPMODE\", \"1\", 1);",
        "    setenv(\"DM_FPS_TARGET\", \"60\", 1);",
        "    setenv(\"DM_PRESENT_UPSCALE\", \"metalfx\", 1);",
        "    setenv(\"DM_NVN_ANISO\", \"16\", 1);",
        "    setenv(\"DM_NVN_TEX_MIP_SKIP\", \"0\", 1);",
        "}",
        "const char *_miao_c = getenv(\"DM_MIAO_COLOR\");",
        "const char *_miao_s = getenv(\"DM_MIAO_SHARP\");",
        "if ((_miao_c && strcmp(_miao_c, \"0\") != 0) || (_miao_s && strcmp(_miao_s, \"0\") != 0)) {",
        "    setenv(\"DM_FX_DIRECT\", \"0\", 1);",
        "}",
    ]

    # 1) Ưu tiên chèn ngay sau '{' của định nghĩa hàm boot_thread / dm_main / dm_run_game
    m_def = re.search(
        r"^[ \t]*(?:static[ \t]+)?(?:void[ \t]*\*[ \t]*|int[ \t]+|void[ \t]+)(?:boot_thread|dm_main|dm_run_game)\s*\([^;{}]*\)\s*\{",
        src,
        flags=re.MULTILINE,
    )
    if m_def:
        body = "\n" + "\n".join("    " + ln for ln in hook_lines) + "\n"
        main_m.write_text(src[: m_def.end()] + body + src[m_def.end() :], encoding="utf-8")
        print(f"[LAUNCHER] Đã thêm xử lý Preset + Color vào đầu thân hàm trong {main_m}.")
        return

    # 2) Fallback: chỉ chèn trước lời gọi hàm có thụt lề (bên trong thân hàm)
    m_call = re.search(
        r"^([ \t]+)(?:[A-Za-z_][A-Za-z0-9_]*[ \t]*=[ \t]*)?(?:dm_main|nnosInitialize)\s*\(",
        src,
        flags=re.MULTILINE,
    )
    if m_call:
        indent = m_call.group(1)
        body = "\n".join(indent + ln for ln in hook_lines) + "\n"
        main_m.write_text(src[: m_call.start()] + body + src[m_call.start() :], encoding="utf-8")
        print(f"[LAUNCHER] Đã thêm xử lý Preset + Color trước lời gọi hàm trong {main_m}.")
        return

    print(f"[LAUNCHER] Không thấy vị trí thân hàm an toàn trong {main_m} — bỏ qua để đảm bảo xcodebuild sạch.")


SWIFT_MIAO_V2 = r'''
// ============================================================================
// === MIAO GLASS LAUNCHER v2 + SUPABASE EMAIL GATE + 10-MIN TRIAL + TOOLS ===
// ============================================================================
import Security

private enum MiaoKeychain {
    static let service = "com.miaomiaocutene.fc27.auth"

    static func read(_ account: String) -> String? {
        let q: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: account,
            kSecReturnData as String: true,
            kSecMatchLimit as String: kSecMatchLimitOne
        ]
        var item: CFTypeRef?
        let status = SecItemCopyMatching(q as CFDictionary, &item)
        guard status == errSecSuccess, let data = item as? Data else { return nil }
        return String(data: data, encoding: .utf8)
    }

    static func write(_ value: String, account: String) {
        let data = Data(value.utf8)
        let q: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: account
        ]
        SecItemDelete(q as CFDictionary)
        var add = q
        add[kSecValueData as String] = data
        add[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
        SecItemAdd(add as CFDictionary, nil)
    }

    static func deviceID() -> String {
        if let existing = read("device_id"), !existing.isEmpty {
            return existing
        }
        let fresh = UIDevice.current.identifierForVendor?.uuidString ?? UUID().uuidString
        write(fresh, account: "device_id")
        return fresh
    }
}

private final class MiaoSupporterManager: ObservableObject {
    static let shared = MiaoSupporterManager()

    @Published var emailInput: String = ""
    @Published var isActivated: Bool = false
    @Published var activatedEmail: String = ""
    @Published var statusMessage: String = ""
    @Published var isBusy: Bool = false
    @Published var skippedForTrial: Bool = false
    @Published var remainingTrialSeconds: Int = 600

    private var trialTimer: Timer?
    private weak var trialBannerLabel: UILabel?
    private weak var lockOverlayView: UIView?

    private var supabaseURL: String {
        (Bundle.main.object(forInfoDictionaryKey: "MiaoSupabaseURL") as? String ?? "")
            .trimmingCharacters(in: .whitespacesAndNewlines)
            .trimmingCharacters(in: CharacterSet(charactersIn: "/"))
    }

    private var supabaseAnonKey: String {
        (Bundle.main.object(forInfoDictionaryKey: "MiaoSupabaseAnonKey") as? String ?? "")
            .trimmingCharacters(in: .whitespacesAndNewlines)
    }

    var isConfigured: Bool {
        !supabaseURL.isEmpty && !supabaseAnonKey.isEmpty
    }

    private init() {
        let savedEmail = MiaoKeychain.read("activated_email") ?? ""
        let savedAt = Double(MiaoKeychain.read("activated_at") ?? "0") ?? 0
        self.emailInput = savedEmail
        // Offline grace 7 ngày (604800 giây)
        if !savedEmail.isEmpty && (Date().timeIntervalSince1970 - savedAt) < 604800 {
            self.isActivated = true
            self.activatedEmail = savedEmail
        }
        if let localStart = Double(MiaoKeychain.read("trial_started_at") ?? "0"), localStart > 0 {
            let elapsed = Int(Date().timeIntervalSince1970 - localStart)
            self.remainingTrialSeconds = max(0, 600 - elapsed)
        }
        if isConfigured && !savedEmail.isEmpty {
            Task { await self.verify(email: savedEmail, silent: true) }
        }
    }

    @MainActor
    func verify(email rawEmail: String, silent: Bool = false) async {
        let email = rawEmail.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        guard !email.isEmpty, email.contains("@") else {
            if !silent { statusMessage = "Vui lòng nhập email hợp lệ (vd: abcd@gmail.com)." }
            return
        }
        guard isConfigured, let url = URL(string: "\(supabaseURL)/rest/v1/rpc/miao_verify_supporter") else {
            if !silent { statusMessage = "Chưa cấu hình SUPABASE_URL / SUPABASE_ANON_KEY khi build." }
            return
        }
        if !silent {
            isBusy = true
            statusMessage = "Đang kiểm tra với hệ thống..."
        }
        defer { if !silent { isBusy = false } }

        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.timeoutInterval = 15
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.setValue(supabaseAnonKey, forHTTPHeaderField: "apikey")
        req.setValue("Bearer \(supabaseAnonKey)", forHTTPHeaderField: "Authorization")

        let payload: [String: String] = [
            "p_email": email,
            "p_device_id": MiaoKeychain.deviceID()
        ]
        req.httpBody = try? JSONSerialization.data(withJSONObject: payload)

        do {
            let (data, _) = try await URLSession.shared.data(for: req)
            if let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
                let ok = (obj["ok"] as? Bool) ?? false
                let msg = (obj["message"] as? String) ?? ""
                if ok {
                    self.isActivated = true
                    self.activatedEmail = email
                    self.emailInput = email
                    MiaoKeychain.write(email, account: "activated_email")
                    MiaoKeychain.write(String(Date().timeIntervalSince1970), account: "activated_at")
                    if !silent { self.statusMessage = msg.isEmpty ? "Kích hoạt thành công!" : msg }
                    self.stopTrialAndUnlockUI()
                } else {
                    self.isActivated = false
                    if !silent { self.statusMessage = msg.isEmpty ? "Email chưa được duyệt." : msg }
                }
            }
        } catch {
            if !silent {
                statusMessage = "Không kết nối được mạng. Hãy bật Wi-Fi/4G rồi thử lại."
            }
        }
    }

    @MainActor
    func beginTrialIfNeeded() {
        guard isConfigured, !isActivated else { return }
        self.skippedForTrial = true
        if MiaoKeychain.read("trial_started_at") == nil {
            MiaoKeychain.write(String(Date().timeIntervalSince1970), account: "trial_started_at")
        }
        // Đồng bộ giờ máy chủ Supabase để chống chỉnh lùi giờ iPhone
        Task { await self.syncTrialWithServer() }
        self.startTrialCountdown()
    }

    @MainActor
    private func syncTrialWithServer() async {
        guard let url = URL(string: "\(supabaseURL)/rest/v1/rpc/miao_check_trial") else { return }
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.timeoutInterval = 12
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.setValue(supabaseAnonKey, forHTTPHeaderField: "apikey")
        req.setValue("Bearer \(supabaseAnonKey)", forHTTPHeaderField: "Authorization")
        req.httpBody = try? JSONSerialization.data(withJSONObject: ["p_device_id": MiaoKeychain.deviceID()])
        if let (data, _) = try? await URLSession.shared.data(for: req),
           let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
           let rem = obj["remaining_seconds"] as? Int {
            self.remainingTrialSeconds = min(self.remainingTrialSeconds, max(0, rem))
            if self.remainingTrialSeconds <= 0 {
                self.showTrialExpiredOverlay()
            }
        }
    }

    @MainActor
    private func startTrialCountdown() {
        trialTimer?.invalidate()
        installTrialBanner()
        trialTimer = Timer.scheduledTimer(withTimeInterval: 1.0, repeats: true) { [weak self] _ in
            Task { @MainActor in
                guard let self = self else { return }
                if self.isActivated {
                    self.stopTrialAndUnlockUI()
                    return
                }
                if self.remainingTrialSeconds > 0 {
                    self.remainingTrialSeconds -= 1
                    self.updateTrialBannerText()
                }
                if self.remainingTrialSeconds <= 0 {
                    self.trialTimer?.invalidate()
                    self.showTrialExpiredOverlay()
                }
            }
        }
    }

    @MainActor
    private func keyWindow() -> UIWindow? {
        UIApplication.shared.connectedScenes
            .compactMap { $0 as? UIWindowScene }
            .flatMap { $0.windows }
            .first { $0.isKeyWindow }
    }

    @MainActor
    private func installTrialBanner() {
        guard let win = keyWindow() else { return }
        if trialBannerLabel != nil {
            updateTrialBannerText()
            return
        }
        let lbl = UILabel()
        lbl.font = .systemFont(ofSize: 11, weight: .semibold)
        lbl.textColor = .white
        lbl.textAlignment = .center
        lbl.backgroundColor = UIColor(red: 0.85, green: 0.20, blue: 0.50, alpha: 0.72)
        lbl.layer.cornerRadius = 10
        lbl.layer.masksToBounds = true
        lbl.translatesAutoresizingMaskIntoConstraints = false
        win.addSubview(lbl)
        NSLayoutConstraint.activate([
            lbl.topAnchor.constraint(equalTo: win.safeAreaLayoutGuide.topAnchor, constant: 4),
            lbl.centerXAnchor.constraint(equalTo: win.centerXAnchor),
            lbl.heightAnchor.constraint(equalToConstant: 22),
            lbl.widthAnchor.constraint(greaterThanOrEqualToConstant: 260)
        ])
        self.trialBannerLabel = lbl
        updateTrialBannerText()
    }

    @MainActor
    private func updateTrialBannerText() {
        let m = remainingTrialSeconds / 60
        let s = remainingTrialSeconds % 60
        let timeStr = String(format: "%02d:%02d", m, s)
        trialBannerLabel?.text = "  Bạn đang chơi bản dùng thử của miaomiaocutene (\(timeStr))  "
    }

    @MainActor
    func showTrialExpiredOverlay() {
        guard !isActivated, let win = keyWindow() else { return }
        if lockOverlayView != nil { return }

        let blur = UIVisualEffectView(effect: UIBlurEffect(style: .systemUltraThinMaterialDark))
        blur.frame = win.bounds
        blur.autoresizingMask = [.flexibleWidth, .flexibleHeight]

        let card = UIStackView()
        card.axis = .vertical
        card.spacing = 12
        card.alignment = .fill
        card.translatesAutoresizingMaskIntoConstraints = false
        card.backgroundColor = UIColor(red: 0.14, green: 0.08, blue: 0.12, alpha: 0.92)
        card.layer.cornerRadius = 20
        card.layer.borderWidth = 1.2
        card.layer.borderColor = UIColor(red: 1.0, green: 0.65, blue: 0.82, alpha: 0.8).cgColor
        card.isLayoutMarginsRelativeArrangement = true
        card.layoutMargins = UIEdgeInsets(top: 20, left: 20, bottom: 20, right: 20)

        let title = UILabel()
        title.text = "Hết 10 phút chơi thử"
        title.font = .systemFont(ofSize: 20, weight: .bold)
        title.textColor = UIColor(red: 1.0, green: 0.72, blue: 0.86, alpha: 1.0)
        title.textAlignment = .center

        let desc = UILabel()
        desc.text = "Bạn đang chơi bản dùng thử Port by miaomiaocutene.\nNhập Email đã được duyệt để tiếp tục chơi không giới hạn, hoặc nhắn Discord để kích hoạt."
        desc.font = .systemFont(ofSize: 13)
        desc.textColor = .white
        desc.numberOfLines = 0
        desc.textAlignment = .center

        let tf = UITextField()
        tf.placeholder = "Nhập email (vd: abcd@gmail.com)"
        tf.text = self.emailInput
        tf.keyboardType = .emailAddress
        tf.autocapitalizationType = .none
        tf.autocorrectionType = .no
        tf.borderStyle = .roundedRect
        tf.backgroundColor = UIColor.white.withAlphaComponent(0.92)
        tf.textColor = .black

        let errLbl = UILabel()
        errLbl.font = .systemFont(ofSize: 12, weight: .medium)
        errLbl.textColor = UIColor(red: 1.0, green: 0.82, blue: 0.45, alpha: 1.0)
        errLbl.numberOfLines = 0
        errLbl.textAlignment = .center

        let verifyBtn = UIButton(type: .system)
        verifyBtn.setTitle("Kích hoạt ngay", for: .normal)
        verifyBtn.titleLabel?.font = .systemFont(ofSize: 15, weight: .bold)
        verifyBtn.setTitleColor(.white, for: .normal)
        verifyBtn.backgroundColor = UIColor(red: 0.90, green: 0.25, blue: 0.56, alpha: 1.0)
        verifyBtn.layer.cornerRadius = 12
        verifyBtn.heightAnchor.constraint(equalToConstant: 42).isActive = true
        verifyBtn.addAction(UIAction { [weak self, weak tf, weak errLbl] _ in
            guard let self = self else { return }
            let mail = tf?.text ?? ""
            errLbl?.text = "Đang kiểm tra..."
            Task { @MainActor in
                await self.verify(email: mail, silent: false)
                errLbl?.text = self.statusMessage
            }
        }, for: .touchUpInside)

        let discordBtn = UIButton(type: .system)
        discordBtn.setTitle("Mở Discord miaomiaocutene", for: .normal)
        discordBtn.titleLabel?.font = .systemFont(ofSize: 13, weight: .semibold)
        discordBtn.setTitleColor(UIColor(red: 1.0, green: 0.78, blue: 0.90, alpha: 1.0), for: .normal)
        discordBtn.addAction(UIAction { _ in
            if let u = URL(string: "https://discord.com/users/893716299014873088") {
                UIApplication.shared.open(u)
            }
        }, for: .touchUpInside)

        card.addArrangedSubview(title)
        card.addArrangedSubview(desc)
        card.addArrangedSubview(tf)
        card.addArrangedSubview(errLbl)
        card.addArrangedSubview(verifyBtn)
        card.addArrangedSubview(discordBtn)

        blur.contentView.addSubview(card)
        NSLayoutConstraint.activate([
            card.centerXAnchor.constraint(equalTo: blur.contentView.centerXAnchor),
            card.centerYAnchor.constraint(equalTo: blur.contentView.centerYAnchor),
            card.widthAnchor.constraint(lessThanOrEqualToConstant: 360),
            card.leadingAnchor.constraint(greaterThanOrEqualTo: blur.contentView.leadingAnchor, constant: 20),
            card.trailingAnchor.constraint(lessThanOrEqualTo: blur.contentView.trailingAnchor, constant: -20)
        ])

        win.addSubview(blur)
        self.lockOverlayView = blur
    }

    @MainActor
    func stopTrialAndUnlockUI() {
        trialTimer?.invalidate()
        trialTimer = nil
        trialBannerLabel?.removeFromSuperview()
        trialBannerLabel = nil
        lockOverlayView?.removeFromSuperview()
        lockOverlayView = nil
    }
}

private struct MiaoScrollOffsetKey: PreferenceKey {
    static var defaultValue: CGFloat = 0
    static func reduce(value: inout CGFloat, nextValue: () -> CGFloat) {
        value = nextValue()
    }
}

private struct MiaoCatIcon: Shape {
    func path(in rect: CGRect) -> Path {
        var p = Path()
        let w = rect.width, h = rect.height
        p.move(to: CGPoint(x: w * 0.16, y: h * 0.42))
        p.addLine(to: CGPoint(x: w * 0.22, y: h * 0.12))
        p.addLine(to: CGPoint(x: w * 0.40, y: h * 0.30))
        p.addQuadCurve(to: CGPoint(x: w * 0.60, y: h * 0.30), control: CGPoint(x: w * 0.50, y: h * 0.26))
        p.addLine(to: CGPoint(x: w * 0.78, y: h * 0.12))
        p.addLine(to: CGPoint(x: w * 0.84, y: h * 0.42))
        p.addQuadCurve(to: CGPoint(x: w * 0.50, y: h * 0.88), control: CGPoint(x: w * 0.88, y: h * 0.82))
        p.addQuadCurve(to: CGPoint(x: w * 0.16, y: h * 0.42), control: CGPoint(x: w * 0.12, y: h * 0.82))
        p.closeSubpath()
        return p
    }
}

private struct MiaoGlassRowBackground: View {
    var body: some View {
        Rectangle()
            .fill(.ultraThinMaterial)
            .overlay(Color(red: 1.0, green: 0.90, blue: 0.95).opacity(0.24))
    }
}

private struct MiaoFullScreenBackdrop: View {
    private func loadBackgroundImage() -> UIImage? {
        for name in ["miao_bg.jpg", "miao_bg.png", "launcher_bg.jpg", "launcher_bg.png"] {
            let comps = name.split(separator: ".")
            if comps.count == 2,
               let path = Bundle.main.path(forResource: String(comps[0]), ofType: String(comps[1])),
               let img = UIImage(contentsOfFile: path) {
                return img
            }
        }
        return nil
    }

    var body: some View {
        ZStack {
            if let uiImg = loadBackgroundImage() {
                Image(uiImage: uiImg)
                    .resizable()
                    .scaledToFill()
                    .ignoresSafeArea()
                Color(red: 0.08, green: 0.04, blue: 0.07)
                    .opacity(0.26)
                    .ignoresSafeArea()
                Color(red: 1.0, green: 0.84, blue: 0.92)
                    .opacity(0.16)
                    .ignoresSafeArea()
            } else {
                LinearGradient(
                    colors: [
                        Color(red: 0.22, green: 0.12, blue: 0.19),
                        Color(red: 0.12, green: 0.07, blue: 0.13)
                    ],
                    startPoint: .topLeading,
                    endPoint: .bottomTrailing
                )
                .ignoresSafeArea()
            }
        }
    }
}

private struct MiaoFloatingCreditHeader: View {
    let scrolled: Bool
    private let discordURL = URL(string: "https://discord.com/users/893716299014873088")!

    var body: some View {
        Link(destination: discordURL) {
            HStack(spacing: 8) {
                MiaoCatIcon()
                    .fill(Color(red: 0.95, green: 0.30, blue: 0.60))
                    .frame(width: scrolled ? 16 : 20, height: scrolled ? 16 : 20)
                Text("Port by miaomiaocutene")
                    .font(scrolled ? .footnote.weight(.bold) : .headline.weight(.bold))
                    .foregroundColor(Color(red: 0.98, green: 0.88, blue: 0.94))
                    .lineLimit(1)
            }
            .padding(.vertical, scrolled ? 6 : 9)
            .padding(.horizontal, 18)
            .background(
                Capsule(style: .continuous)
                    .fill(.ultraThinMaterial)
                    .overlay(
                        Capsule(style: .continuous)
                            .fill(Color(red: 0.85, green: 0.22, blue: 0.52).opacity(scrolled ? 0.28 : 0.45))
                    )
            )
            .overlay(
                Capsule(style: .continuous)
                    .stroke(Color.white.opacity(scrolled ? 0.35 : 0.60), lineWidth: 1.0)
            )
            .shadow(color: Color.black.opacity(scrolled ? 0.10 : 0.22), radius: 8, y: 3)
        }
        .buttonStyle(.plain)
        .opacity(scrolled ? 0.58 : 1.0)
        .padding(.top, 4)
        .padding(.bottom, 4)
        .animation(.easeInOut(duration: 0.20), value: scrolled)
    }
}

private enum MiaoFileHelper {
    static func docsURL() -> URL {
        FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
    }

    static func romfsStatus() -> (found: Bool, label: String) {
        let fm = FileManager.default
        let docs = docsURL()
        if let items = try? fm.contentsOfDirectory(at: docs, includingPropertiesForKeys: [.fileSizeKey]) {
            for item in items where item.lastPathComponent.lowercased() == "romfs.img" {
                let sz = (try? item.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? 0
                let gb = Double(sz) / 1_073_741_824.0
                return (true, String(format: "Đã nhận dữ liệu game (%.1f GB)", gb))
            }
        }
        return (false, "Chưa thấy romfs.img trong thư mục Documents")
    }

    static func resetSaveFolder() -> String {
        let fm = FileManager.default
        let docs = docsURL()
        for name in ["save", "save.work"] {
            let p = docs.appendingPathComponent(name)
            if fm.fileExists(atPath: p.path) {
                try? fm.removeItem(at: p)
            }
        }
        return "Đã xóa sạch Save cũ! Bấm Chơi ngay để game tự tạo Save mới."
    }

    static func installSquadManual() -> String {
        let fm = FileManager.default
        guard let src = Bundle.main.url(forResource: "miao_default_save", withExtension: nil)
                ?? Bundle.main.resourceURL?.appendingPathComponent("miao_default_save"),
              fm.fileExists(atPath: src.path) else {
            return "Chưa nhúng gói Squad chuyển nhượng trong bản IPA này."
        }
        let dst = docsURL().appendingPathComponent("save", isDirectory: true)
        do {
            try fm.createDirectory(at: dst, withIntermediateDirectories: true)
            let items = try fm.contentsOfDirectory(at: src, includingPropertiesForKeys: nil)
            for item in items {
                let target = dst.appendingPathComponent(item.lastPathComponent)
                if fm.fileExists(atPath: target.path) { try? fm.removeItem(at: target) }
                try fm.copyItem(at: item, to: target)
            }
            return "Đã chép Squad chuyển nhượng! Vào game → Cài đặt → Hồ sơ → Load Squads."
        } catch {
            return "Không thể chép Squad: \(error.localizedDescription)"
        }
    }
}

private struct MiaoTopToolsSection: View {
    @ObservedObject private var auth = MiaoSupporterManager.shared
    @State private var saveNotice: String = ""
    @State private var confirmResetSave: Bool = false

    var body: some View {
        // 1) Khung kích hoạt Email Supabase (nhập trước khi chơi + nút nhỏ Bỏ qua)
        if auth.isConfigured {
            Section {
                if auth.isActivated {
                    HStack(spacing: 8) {
                        Image(systemName: "checkmark.seal.fill")
                            .foregroundColor(.green)
                        Text("Đã kích hoạt: \(auth.activatedEmail)")
                            .font(.subheadline.weight(.semibold))
                            .foregroundColor(.primary)
                    }
                } else {
                    VStack(alignment: .leading, spacing: 8) {
                        HStack(spacing: 6) {
                            Image(systemName: "envelope.badge.shield.half.filled")
                                .foregroundColor(Color(red: 0.92, green: 0.28, blue: 0.58))
                            Text("Kích hoạt bản quyền (Email)")
                                .font(.subheadline.weight(.bold))
                        }
                        HStack(spacing: 8) {
                            TextField("Nhập email (vd: abcd@gmail.com)", text: $auth.emailInput)
                                .textInputAutocapitalization(.never)
                                .autocorrectionDisabled(true)
                                .keyboardType(.emailAddress)
                                .textFieldStyle(.roundedBorder)
                            Button(auth.isBusy ? "..." : "Kích hoạt") {
                                Task { await auth.verify(email: auth.emailInput) }
                            }
                            .buttonStyle(.borderedProminent)
                            .tint(Color(red: 0.88, green: 0.24, blue: 0.55))
                            .disabled(auth.isBusy)
                        }
                        HStack {
                            if !auth.statusMessage.isEmpty {
                                Text(auth.statusMessage)
                                    .font(.caption)
                                    .foregroundColor(.orange)
                            }
                            Spacer()
                            Button("Bỏ qua (Chơi thử 10 phút)") {
                                auth.beginTrialIfNeeded()
                            }
                            .font(.caption.weight(.medium))
                            .foregroundColor(.secondary)
                        }
                    }
                    .padding(.vertical, 2)
                }
            }
            .listRowBackground(MiaoGlassRowBackground())
        }

        // 2) Trạng thái romfs.img + Quản lý Save an toàn
        Section {
            let st = MiaoFileHelper.romfsStatus()
            HStack(spacing: 8) {
                Circle()
                    .fill(st.found ? Color.green : Color.red)
                    .frame(width: 9, height: 9)
                Text(st.label)
                    .font(.footnote.weight(.medium))
            }

            HStack(spacing: 12) {
                Button {
                    saveNotice = MiaoFileHelper.installSquadManual()
                } label: {
                    Label("Cài Squad", systemImage: "arrow.down.doc.fill")
                        .font(.footnote.weight(.semibold))
                }
                .buttonStyle(.bordered)
                .tint(Color(red: 0.90, green: 0.26, blue: 0.56))

                Button(role: .destructive) {
                    confirmResetSave = true
                } label: {
                    Label("Đặt lại Save", systemImage: "trash")
                        .font(.footnote.weight(.semibold))
                }
                .buttonStyle(.bordered)
            }

            if !saveNotice.isEmpty {
                Text(saveNotice)
                    .font(.caption)
                    .foregroundColor(Color(red: 0.98, green: 0.78, blue: 0.88))
            }
        }
        .listRowBackground(MiaoGlassRowBackground())
        .alert("Xóa toàn bộ Save cũ?", isPresented: $confirmResetSave) {
            Button("Hủy", role: .cancel) {}
            Button("Xóa Save", role: .destructive) {
                saveNotice = MiaoFileHelper.resetSaveFolder()
            }
        } message: {
            Text("Dùng khi game bị crash lúc vừa vào menu do file save lỗi.")
        }
    }
}

private struct MiaoListGlassModifier: ViewModifier {
    @State private var isScrolled: Bool = false

    func body(content: Content) -> some View {
        Group {
            if #available(iOS 16.0, *) {
                content
                    .scrollContentBackground(.hidden)
                    .background(Color.clear)
                    .safeAreaInset(edge: .top, spacing: 6) {
                        MiaoFloatingCreditHeader(scrolled: isScrolled)
                    }
            } else {
                content
                    .background(Color.clear)
                    .safeAreaInset(edge: .top, spacing: 6) {
                        MiaoFloatingCreditHeader(scrolled: isScrolled)
                    }
            }
        }
        .onPreferenceChange(MiaoScrollOffsetKey.self) { val in
            let nowScrolled = val < 40
            if nowScrolled != isScrolled {
                isScrolled = nowScrolled
            }
        }
    }
}

private struct MiaoRootBackdropModifier: ViewModifier {
    func body(content: Content) -> some View {
        ZStack {
            MiaoFullScreenBackdrop()
            content
                .background(Color.clear)
        }
        .onDisappear {
            // Khi rời Launcher vào game: nếu chưa kích hoạt Supabase thì bật bộ đếm chơi thử 10 phút
            Task { @MainActor in
                MiaoSupporterManager.shared.beginTrialIfNeeded()
            }
        }
    }
}
'''


def find_matching_brace(text: str, open_brace_idx: int) -> int:
    depth = 0
    i = open_brace_idx
    in_str = False
    while i < len(text):
        ch = text[i]
        if ch == '"' and (i == 0 or text[i - 1] != "\\"):
            in_str = not in_str
        elif not in_str:
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return i
        i += 1
    return -1


def patch_launcher_swift(engine_dir: Path) -> None:
    candidates = [
        engine_dir / "dm/ios/Sources/Launcher.swift",
        engine_dir / "src/dm/ios/Sources/Launcher.swift",
    ]
    target = next((p for p in candidates if p.is_file()), None)
    if not target:
        raise RuntimeError("Không tìm thấy Launcher.swift trong engine!")

    orig = target.read_text(encoding="utf-8")
    if "MiaoRootBackdropModifier" in orig:
        print(f"[LAUNCHER] {target} đã được vá v2 trước đó.")
        return

    src = orig

    # 1) Việt hóa các nhãn cứng thường gặp trên cột trái của Launcher
    src = src.replace('Text("Play")', 'Text("Chơi ngay")')
    src = src.replace('Button("Play"', 'Button("Chơi ngay"')
    src = src.replace('"Version ', '"Phiên bản ')
    src = src.replace('Color.black', 'Color.clear')
    src = src.replace('Color(.systemBackground)', 'Color.clear')
    src = src.replace('Color(.systemGroupedBackground)', 'Color.clear')

    # 2) Gắn nền kính mờ vào TẤT CẢ các Section bên trong List/Form để hết ô đen đặc
    patched_list = None
    for kind, pat in [
        ("form", r"Form\s*\{"),
        ("list", r"List\s*\{"),
        ("vstack", r"VStack(?:\([^)]*\))?\s*\{"),
    ]:
        m = re.search(pat, src)
        if not m:
            continue
        open_idx = m.end() - 1
        close_idx = find_matching_brace(src, open_idx)
        if close_idx == -1:
            continue

        inner = src[m.end() : close_idx]
        if kind in ("form", "list"):
            # Gắn .listRowBackground(MiaoGlassRowBackground()) vào cuối mỗi Section { ... }
            out_inner = []
            pos = 0
            for sm in re.finditer(r"Section\s*(?:\([^)]*\))?\s*\{", inner):
                if sm.start() < pos:
                    continue
                s_open = sm.end() - 1
                s_close = find_matching_brace(inner, s_open)
                if s_close == -1:
                    continue
                # Nuốt luôn các trailing closure header: { ... } / footer: { ... } của Section trước khi gắn modifier
                while True:
                    m_trail = re.match(r"\s*(?:header|footer)\s*:\s*\{", inner[s_close + 1 :])
                    if not m_trail:
                        break
                    t_open = s_close + 1 + m_trail.end() - 1
                    t_close = find_matching_brace(inner, t_open)
                    if t_close == -1:
                        break
                    s_close = t_close
                out_inner.append(inner[pos : s_close + 1])
                out_inner.append("\n            .listRowBackground(MiaoGlassRowBackground())")
                pos = s_close + 1
            out_inner.append(inner[pos:])
            inner_glass = "".join(out_inner)

            top_inject = (
                "\n            Color.clear\n"
                "                .frame(height: 1)\n"
                "                .listRowBackground(Color.clear)\n"
                "                .listRowInsets(EdgeInsets())\n"
                "                .background(\n"
                "                    GeometryReader { geo in\n"
                "                        Color.clear.preference(\n"
                "                            key: MiaoScrollOffsetKey.self,\n"
                "                            value: geo.frame(in: .global).minY\n"
                "                        )\n"
                "                    }\n"
                "                )\n"
                "            MiaoTopToolsSection()\n"
            )
            patched_list = (
                src[: m.end()]
                + top_inject
                + inner_glass
                + src[close_idx : close_idx + 1]
                + "\n        .modifier(MiaoListGlassModifier())"
                + src[close_idx + 1 :]
            )
        else:
            patched_list = (
                src[: m.end()]
                + "\n            MiaoTopToolsSection()\n"
                + inner
                + src[close_idx : close_idx + 1]
                + "\n        .modifier(MiaoListGlassModifier())"
                + src[close_idx + 1 :]
            )
        print(f"[LAUNCHER] Đã tiêm 100% kính mờ + Supabase Gate vào {kind} của {target}")
        break

    if not patched_list:
        raise RuntimeError("Không tìm thấy Form/List/VStack trong Launcher.swift!")

    # 3) Phủ ảnh nền toàn màn hình lên root container (HStack / NavigationView / body) để cả cột trái cũng hiện ảnh nền
    body_m = re.search(r"var\s+body\s*:\s*some\s+View\s*\{", patched_list)
    if body_m:
        b_open = body_m.end() - 1
        b_close = find_matching_brace(patched_list, b_open)
        if b_close != -1:
            body_inner = patched_list[b_open + 1 : b_close]
            wrapped_body = (
                "\n        Group {\n"
                + body_inner
                + "\n        }\n"
                "        .modifier(MiaoRootBackdropModifier())\n"
            )
            patched_list = patched_list[: b_open + 1] + wrapped_body + patched_list[b_close:]
            print("[LAUNCHER] Đã bọc toàn bộ body bằng MiaoRootBackdropModifier (phủ cả cột trái & phải).")

    header_add = ""
    if "import UIKit" not in patched_list:
        header_add = "import UIKit\n"

    final_swift = header_add + patched_list + "\n" + SWIFT_MIAO_V2

    backup = target.with_suffix(".swift.bak")
    shutil.copy2(target, backup)
    target.write_text(final_swift, encoding="utf-8")

    if shutil.which("xcrun"):
        res = subprocess.run(["xcrun", "swiftc", "-parse", str(target)], capture_output=True, text=True)
        if res.returncode != 0:
            print("ERROR: swiftc -parse lỗi trên Launcher.swift:\n", res.stderr)
            shutil.move(str(backup), str(target))
            raise SystemExit(1)
        print("[LAUNCHER] Kiểm tra cú pháp Launcher.swift (swiftc -parse): OK!")
    backup.unlink(missing_ok=True)



def patch_disable_auto_save(engine_dir: Path) -> None:
    """
    Tắt tự động bung save (autoInstallIfEmpty) khi mới vào game để tránh lỗi crash 0x764824c63c
    trên iPhone 15 Pro / bản update mới; người dùng vẫn có thể bấm nút 'Cài Squad' thủ công.
    """
    ios_src = engine_dir / "dm/ios/Sources"
    if not ios_src.is_dir():
        return
    patched_any = False
    for sf in ios_src.rglob("*.swift"):
        txt = sf.read_text(encoding="utf-8")
        if "autoInstallIfEmpty" not in txt or "MIAO_DISABLE_AUTOSAVE" in txt:
            continue
        new_txt = re.sub(
            r"(func\s+autoInstallIfEmpty\s*\([^)]*\)\s*\{)",
            r"\1\n        return // MIAO_DISABLE_AUTOSAVE: tránh crash save khi khởi động",
            txt,
        )
        new_txt = re.sub(
            r"^([ \t]*)([A-Za-z0-9_.]+\.autoInstallIfEmpty\s*\(\s*\))",
            r"\1// MIAO_DISABLE_AUTOSAVE: \2",
            new_txt,
            flags=re.MULTILINE,
        )
        if new_txt != txt:
            sf.write_text(new_txt, encoding="utf-8")
            print(f"[LAUNCHER] Đã tắt autoInstallIfEmpty() trong {sf.name}.")
            patched_any = True
    if not patched_any:
        print("[LAUNCHER] Không thấy autoInstallIfEmpty() để tắt (đã an toàn).")


def main():
    ap = argparse.ArgumentParser(description="Đại tu Glass Launcher v2 + Supabase Email + 10-Min Trial")
    ap.add_argument("--engine-dir", type=Path, required=True, help="Thư mục engine nxnative")
    args = ap.parse_args()
    engine_dir = args.engine_dir.resolve()
    patch_settings_tsv(engine_dir)
    patch_main_m_presets(engine_dir)
    patch_launcher_swift(engine_dir)
    patch_disable_auto_save(engine_dir)


if __name__ == "__main__":
    main()