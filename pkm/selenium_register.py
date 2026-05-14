"""
Khung Selenium để mở form đăng ký và điền email + mật khẩu (CSS selector tuỳ site).

Mỗi dịch vụ có HTML khác nhau — không có một flow chung cho “mọi site”.
Bạn điền URL + selector ô email, password, nút submit; có thể mở rộng script riêng cho từng domain.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Optional

from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager


@dataclass
class SignupResult:
    ok: bool
    message: str


def fill_registration_form(
    *,
    url: str,
    email: str,
    password: str,
    css_email: str,
    css_password: str,
    css_submit: str,
    headless: bool = False,
    wait_seconds: int = 15,
    pause_after_submit: float = 2.0,
) -> SignupResult:
    """
    Mở `url`, chờ element, điền email/password, bấm submit.

    `css_*` là CSS selector (vd: #email, input[name=\"password\"], button[type=submit]).
    """
    url = url.strip()
    if not url.startswith("http"):
        return SignupResult(False, "URL phải bắt đầu bằng http/https")

    opts = Options()
    if headless:
        opts.add_argument("--headless=new")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--window-size=1280,900")

    try:
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=opts)
    except WebDriverException as exc:
        return SignupResult(False, f"Không khởi tạo Chrome: {exc}")

    wait = WebDriverWait(driver, wait_seconds)
    try:
        driver.get(url)
        email_el = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, css_email)))
        pwd_el = driver.find_element(By.CSS_SELECTOR, css_password)
        email_el.clear()
        email_el.send_keys(email)
        pwd_el.clear()
        pwd_el.send_keys(password)
        submit_el = driver.find_element(By.CSS_SELECTOR, css_submit)
        submit_el.click()
        time.sleep(pause_after_submit)
        return SignupResult(
            True,
            f"Đã gửi form. URL hiện tại: {driver.current_url[:200]}",
        )
    except TimeoutException:
        return SignupResult(
            False,
            "Timeout: không thấy ô email hoặc trang quá chậm — kiểm tra selector / URL.",
        )
    except Exception as exc:
        return SignupResult(False, f"Lỗi: {exc}")
    finally:
        driver.quit()
