# Cloudflare Email Tool

Tool dòng lệnh giúp **tự động tạo email** từ domain bạn đang quản lý trên Cloudflare, thông qua tính năng **Email Routing** (miễn phí của Cloudflare).

Ví dụ: bạn có domain `example.com` → tool sẽ tạo `alice@example.com`, `bob@example.com`, … và forward tất cả về một email đích như Gmail/Outlook.

---

## 1. Yêu cầu trước khi dùng

1. **Domain đã trỏ về Cloudflare** (nameserver Cloudflare).
2. **Bật Email Routing** một lần duy nhất trong dashboard:
   - Vào https://dash.cloudflare.com/ → chọn domain.
   - Sidebar trái → **Email** → **Email Routing** → bấm **Enable Email Routing** (Cloudflare sẽ tự thêm các bản ghi MX/TXT cần thiết).
3. **Thêm và xác thực email đích** (destination address) trong cùng trang Email Routing — email này nhận thư xác thực, bạn phải bấm link xác nhận.
4. **Python 3.10+** đã cài trên máy.

---

## 2. Lấy thông tin Cloudflare

### 2.1 API Token

1. Mở https://dash.cloudflare.com/profile/api-tokens
2. **Create Token** → **Create Custom Token**
3. Đặt tên (ví dụ `email-tool`), chọn permissions tối thiểu:
   - `Zone` → `Email Routing Rules` → **Edit**
   - `Zone` → `Zone` → **Read**
4. **Zone Resources**: `Include` → `Specific zone` → chọn domain của bạn.
5. **Continue to summary** → **Create Token** → **copy** token (chỉ hiện 1 lần!).

> **Tùy chọn**: nếu muốn dùng tool để thêm destination email mới (thay vì làm trong dashboard), thêm permission `Account` → `Email Routing Addresses` → **Edit** (kèm `Account Resources` = account của bạn). Không bắt buộc.

### 2.2 Zone ID

- Vào dashboard → chọn domain → cuộn xuống mục **API** ở cột phải → copy **Zone ID**.

---

## 3. Cài đặt

### Cách 1 — dùng script sẵn (Windows, dễ nhất)

```powershell
# Mở PowerShell hoặc CMD ở thư mục pkm
.\setup.bat
```

Script sẽ:
- Tạo virtualenv `.venv`
- Cài tất cả thư viện trong `requirements.txt`
- Copy `.env.example` thành `.env`

Sau đó mở file `.env` và điền 4 giá trị:

```
CLOUDFLARE_API_TOKEN=...
CLOUDFLARE_ZONE_ID=...
DOMAIN=example.com
DEFAULT_DESTINATION_EMAIL=ban@gmail.com
```

### Cách 2 — thủ công

```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
# rồi sửa file .env
```

---

## 4. Sử dụng

Trên Windows dùng `run.bat <lệnh>` (đã tự kích hoạt venv).
Trên Linux/macOS dùng `python main.py <lệnh>`.

### 4.1 Kiểm tra cấu hình

```powershell
run.bat status
```

Hiển thị domain, trạng thái Email Routing, danh sách destination đã verify.

### 4.2 Tạo 1 email

```powershell
run.bat create alice
run.bat create support --to other@gmail.com
```

→ Tạo `alice@<domain>` forward về destination mặc định (hoặc `--to`).

### 4.3 Sinh hàng loạt email ngẫu nhiên

```powershell
run.bat random 10
run.bat random 20 --style name --prefix vip
run.bat random 50 --style hex --length 10 --output emails_output.txt
```

Các `--style`:
- `word`   → ghép từ: `happytiger42`
- `name`   → kiểu tên người: `brave.fox12`
- `random` → ký tự ngẫu nhiên: `k8f2nq3p`
- `hex`    → hex ngẫu nhiên: `9af2c7`

Thêm `-y` (yes) để bỏ qua xác nhận, `-o file.txt|.csv` để lưu danh sách.

### 4.4 Tạo hàng loạt từ file

Chuẩn bị file `my_emails.txt`:

```
alice
bob
support
sales
```

Rồi chạy:

```powershell
run.bat bulk my_emails.txt
```

(Có sẵn `emails.example.txt` để bạn test.)

### 4.5 Liệt kê rules hiện có

```powershell
run.bat list
run.bat list --search alice
run.bat list --export rules.csv
```

### 4.6 Xóa rule

```powershell
run.bat delete <rule_id>          # rule_id lấy từ lệnh list
run.bat delete-all --match alice  # xóa tất cả rule chứa chuỗi "alice"
```

> ⚠️ `delete-all` rất nguy hiểm, luôn xem trước với `list` trước khi xác nhận.

### 4.7 Chế độ tương tác (dành cho người mới)

```powershell
run.bat interactive
```

Menu lựa chọn bằng số, không cần nhớ lệnh.

---

## 5. Cấu trúc thư mục

```
pkm/
├── main.py               # CLI chính (Typer + Rich)
├── cloudflare_email.py   # Wrapper gọi Cloudflare API
├── name_generator.py     # Sinh local-part ngẫu nhiên
├── requirements.txt
├── .env.example          # Mẫu cấu hình
├── .gitignore
├── setup.bat             # Cài đặt nhanh trên Windows
├── run.bat               # Wrapper chạy tool
├── emails.example.txt    # File mẫu cho lệnh bulk
└── README.md
```

---

## 6. Câu hỏi thường gặp

**Q: Có giới hạn số email tạo được không?**
A: Cloudflare cho phép **200 destination addresses** + rất nhiều custom address per zone. Tham khảo: <https://developers.cloudflare.com/email-routing/limits/>.

**Q: Email tạo ra có gửi đi được không?**
A: **Không**. Email Routing chỉ **nhận và forward**. Muốn gửi (SMTP) cần dùng dịch vụ khác (Resend, Mailgun, SendGrid, Zoho, Gmail SMTP relay…).

**Q: Có thể forward sang nhiều email đích cùng lúc?**
A: Trong tool hiện tại mỗi rule forward về 1 destination. Bạn có thể chạy lệnh `create` nhiều lần với cùng local-part nhưng destination khác nhau, hoặc chỉnh sửa trong dashboard.

**Q: Lỗi `destination address not verified`?**
A: Vào dashboard Email Routing → Destination addresses → thêm email đích → vào mailbox bấm link xác thực Cloudflare gửi.

**Q: Lỗi `Authentication error (10000)`?**
A: API token sai hoặc thiếu quyền. Xem lại bước 2.1.

---

## 7. Bảo mật

- **KHÔNG commit** file `.env` lên git (đã có sẵn trong `.gitignore`).
- API token chỉ nên cấp quyền tối thiểu (như mục 2.1). Có thể **revoke** bất kỳ lúc nào tại trang API Tokens.

---

Have fun! Mọi vấn đề/feature mới cứ báo lại để mình mở rộng tool (UI web, gửi email qua SMTP, integrate với Selenium đăng ký tự động…).
