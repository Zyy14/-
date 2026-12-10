"""
自动打开网页并登录功能。

使用 Selenium 自动化浏览器，打开指定网页并完成登录。
"""
from __future__ import annotations

import time
from typing import Optional

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import NoSuchElementException

from utils.logger import setup_logger, logger

setup_logger()


class AutoRefresh:
    """自动刷新和登录管理器。"""

    def __init__(
        self,
        url: str,
        username: str,
        password: str,
        nginx_username: Optional[str] = None,
        nginx_password: Optional[str] = None,
        headless: bool = False,
        timeout: int = 10
    ):
        self.url = url
        self.username = username
        self.password = password
        self.nginx_username = nginx_username
        self.nginx_password = nginx_password
        self.headless = headless
        self.timeout = timeout
        self.driver: Optional[webdriver.Chrome] = None

    def _init_driver(self) -> webdriver.Chrome:
        """初始化 Chrome WebDriver。"""
        options = webdriver.ChromeOptions()

        if self.headless:
            options.add_argument('--headless')

        options.add_argument('--disable-gpu')
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')
        options.add_argument('--ignore-certificate-errors')
        options.add_argument('--ignore-ssl-errors')

        try:
            driver = webdriver.Chrome(options=options)
            logger.info("Chrome WebDriver 初始化成功")
            return driver
        except Exception as e:
            logger.error(f"Chrome WebDriver 初始化失败: {e}")
            raise

    def open_and_login(self) -> bool:
        """打开网页并自动登录。"""
        try:
            self.driver = self._init_driver()
            logger.info(f"正在打开网页: {self.url}")

            # 如果有 Nginx 认证，构造带认证的 URL
            if self.nginx_username and self.nginx_password:
                logger.info("检测到 Nginx 认证配置，使用 HTTP Basic Auth")
                # 解析 URL 并插入认证信息
                from urllib.parse import urlparse, urlunparse
                parsed = urlparse(self.url)
                # 构造带认证的 netloc: username:password@host:port
                auth_netloc = f"{self.nginx_username}:{self.nginx_password}@{parsed.netloc}"
                auth_url = urlunparse((
                    parsed.scheme,
                    auth_netloc,
                    parsed.path,
                    parsed.params,
                    parsed.query,
                    parsed.fragment
                ))
                self.driver.get(auth_url)
            else:
                self.driver.get(self.url)

            time.sleep(2)

            success = self._perform_login()

            if success:
                logger.info("登录成功")

            return success

        except Exception as e:
            logger.error(f"打开网页或登录失败: {e}")
            return False
        finally:
            if self.driver:
                self.driver.quit()
                logger.info("浏览器已关闭")

    def _perform_login(self) -> bool:
        """执行登录操作。"""
        wait = WebDriverWait(self.driver, self.timeout)

        username_selectors = [
            (By.ID, "username"),
            (By.ID, "user"),
            (By.ID, "login"),
            (By.NAME, "username"),
            (By.NAME, "user"),
            (By.NAME, "login"),
            (By.CSS_SELECTOR, "input[type='text']"),
            (By.CSS_SELECTOR, "input[placeholder*='用户']"),
            (By.CSS_SELECTOR, "input[placeholder*='账号']"),
        ]

        password_selectors = [
            (By.ID, "password"),
            (By.ID, "passwd"),
            (By.ID, "pwd"),
            (By.NAME, "password"),
            (By.NAME, "passwd"),
            (By.NAME, "pwd"),
            (By.CSS_SELECTOR, "input[type='password']"),
        ]

        submit_selectors = [
            (By.ID, "submit"),
            (By.ID, "login"),
            (By.NAME, "submit"),
            (By.NAME, "login"),
            (By.CSS_SELECTOR, "button[type='submit']"),
            (By.CSS_SELECTOR, "input[type='submit']"),
            (By.XPATH, "//button[contains(text(), '登录')]"),
            (By.XPATH, "//button[contains(text(), '登陆')]"),
            (By.XPATH, "//button[contains(text(), 'Login')]"),
            (By.XPATH, "//input[@value='登录']"),
            (By.XPATH, "//input[@value='登陆']"),
        ]

        try:
            # 等待页面加载完成（只等一次）
            wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "input")))

            username_input = None
            for by, selector in username_selectors:
                try:
                    username_input = self.driver.find_element(by, selector)
                    logger.info(f"找到用户名输入框: {by}={selector}")
                    break
                except NoSuchElementException:
                    continue

            if not username_input:
                logger.error("未找到用户名输入框")
                return False

            password_input = None
            for by, selector in password_selectors:
                try:
                    password_input = self.driver.find_element(by, selector)
                    logger.info(f"找到密码输入框: {by}={selector}")
                    break
                except NoSuchElementException:
                    continue

            if not password_input:
                logger.error("未找到密码输入框")
                return False

            submit_button = None
            for by, selector in submit_selectors:
                try:
                    submit_button = self.driver.find_element(by, selector)
                    logger.info(f"找到登录按钮: {by}={selector}")
                    break
                except NoSuchElementException:
                    continue

            if not submit_button:
                logger.warning("未找到登录按钮，将尝试直接提交表单")

            logger.info("正在填写登录信息...")
            username_input.clear()
            username_input.send_keys(self.username)

            password_input.clear()
            password_input.send_keys(self.password)

            time.sleep(1)

            if submit_button:
                submit_button.click()
            else:
                password_input.send_keys(Keys.RETURN)

            logger.info("已提交登录表单")
            time.sleep(3)

            return True

        except Exception as e:
            logger.error(f"登录过程出错: {e}")
            return False
