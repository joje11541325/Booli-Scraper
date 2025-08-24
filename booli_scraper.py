import requests
from bs4 import BeautifulSoup
import os
import time
import random
import json
import logging
from urllib.parse import urljoin, urlparse
import re
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
import pickle

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("booli_advanced_scraper.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("booli_advanced_scraper")

# Constants
BASE_URL = "https://www.booli.se"
BRF_URL_PATTERN = "https://www.booli.se/bostadsrattsforening/{}"
LOGIN_URL = "https://www.booli.se/konto"
OUTPUT_DIR = "energideklarationer"
SUCCESSFUL_DOWNLOADS_FILE = "successful_downloads.json"
FAILED_DOWNLOADS_FILE = "failed_downloads.json"
FAILED_RETRYS_FILE = "failed_retrys.json"
COOKIES_FILE = "booli_cookies.pkl"
VALID_URLS_FILE = "valid_urls.json"  # Added constant for valid URLs file
MAX_BRFS = 100
TEST_BRF_ID = 53365  # Known working BRF ID

# Headers to mimic a browser
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Referer": "https://www.booli.se/",
    "DNT": "1",
}


def load_credentials():
    """Load credentials from a config file or prompt the user."""
    if os.path.exists('booli_credentials.json'):
        with open('booli_credentials.json', 'r') as f:
            creds = json.load(f)
            return creds.get('username'), creds.get('password')
    else:
        # Prompt for credentials
        print("Booli.se credentials are required to access PDF files.")
        username = input("Enter your Booli.se username/email: ")
        print("Enter your Booli.se password: ", end='')
        password = input()

        # Save credentials for future use
        should_save = input(
            "Save credentials for future runs? (y/n): ").lower() == 'y'
        if should_save:
            with open('booli_credentials.json', 'w') as f:
                json.dump({'username': username, 'password': password}, f)

        return username, password


def setup_browser():
    """Set up the Chrome browser with appropriate settings."""
    # Create output directory for PDFs
    if not os.path.exists(OUTPUT_DIR):
        os.makedirs(OUTPUT_DIR)

    # Set up Chrome options for visible browser
    chrome_options = Options()

    # Set download directory to our OUTPUT_DIR (with absolute path)
    prefs = {
        "download.default_directory": os.path.abspath(OUTPUT_DIR),
        "download.prompt_for_download": False,
        "download.directory_upgrade": True,
        "plugins.always_open_pdf_externally": True  # Don't open PDFs in browser
    }
    chrome_options.add_experimental_option("prefs", prefs)

    # Add user agent to mimic real browser
    chrome_options.add_argument(f"user-agent={HEADERS['User-Agent']}")

    # Set window size to be easily visible but not too large
    chrome_options.add_argument("--window-size=1200,800")

    # Create the browser
    logger.info("Starting Chrome browser session")
    driver = webdriver.Chrome(service=Service(
        ChromeDriverManager().install()), options=chrome_options)

    return driver


def login_with_selenium(driver):
    """Use Selenium to log in and save the session cookies."""
    username, password = load_credentials()

    try:
        # Navigate to login page
        driver.get(LOGIN_URL)

        # Wait for the page to load
        logger.info("Waiting for login page to load...")
        time.sleep(3)

        # Handle the cookie consent popup if it appears
        try:
            cookie_buttons = [
                "//button[contains(text(), 'Godkänn')]",
                "//button[@id='didomi-notice-agree-button']",
                "//button[contains(@class, 'didomi-dismiss-button')]"
            ]

            for button_selector in cookie_buttons:
                try:
                    cookie_button = WebDriverWait(driver, 5).until(
                        EC.element_to_be_clickable((By.XPATH, button_selector))
                    )
                    logger.info(
                        f"Found cookie consent button with selector: {button_selector}")
                    driver.execute_script(
                        "arguments[0].click();", cookie_button)
                    logger.info("Clicked cookie consent button")
                    time.sleep(2)
                    break
                except:
                    continue

        except Exception as e:
            logger.warning(
                f"Could not find or click cookie consent button: {str(e)}")

        # Find email field
        email_field = None
        for selector in [
            "//input[@type='email']",
            "//input[@name='email']",
            "//input[@id='input-login-mail']",
            "//input[@placeholder='Ange din e-postadress']"
        ]:
            try:
                email_field = WebDriverWait(driver, 5).until(
                    EC.presence_of_element_located((By.XPATH, selector))
                )
                logger.info(f"Found email field with selector: {selector}")
                break
            except:
                continue

        if not email_field:
            logger.error("Could not find email field")
            return False

        # Input email
        email_field.clear()
        email_field.send_keys(username)
        logger.info("Entered email")

        # Find password field
        password_field = None
        for selector in [
            "//input[@type='password']",
            "//input[@name='password']",
            "//input[@id='input-login-password']",
            "//input[@placeholder='Ange ditt lösenord']"
        ]:
            try:
                password_field = driver.find_element(By.XPATH, selector)
                logger.info(f"Found password field with selector: {selector}")
                break
            except:
                continue

        if not password_field:
            logger.error("Could not find password field")
            return False

        # Input password
        password_field.clear()
        password_field.send_keys(password)
        logger.info("Entered password")

        # Find login button
        submit_button = None
        for selector in [
            "//button[@type='submit']",
            "//button[contains(text(), 'Logga in')]",
            "//button[contains(@class, 'btn-primary')]"
        ]:
            try:
                submit_button = driver.find_element(By.XPATH, selector)
                logger.info(f"Found submit button with selector: {selector}")
                break
            except:
                continue

        if not submit_button:
            logger.error("Could not find submit button")
            return False

        # Scroll to and click the button
        driver.execute_script(
            "arguments[0].scrollIntoView(true);", submit_button)
        logger.info("Scrolled to submit button")
        time.sleep(1)

        driver.execute_script("arguments[0].click();", submit_button)
        logger.info("Clicked submit button")

        # Wait for login to complete
        time.sleep(5)

        # Check if login was successful
        success_indicators = [
            "Logga ut",
            "Min profil",
            "Mina bevakningar",
            "Mitt Booli"
        ]

        login_successful = False
        for indicator in success_indicators:
            if indicator in driver.page_source:
                login_successful = True
                logger.info(
                    f"Login successful, found indicator: '{indicator}'")
                break

        if not login_successful:
            logger.error("Login appears to have failed")
            return False

        # Save cookies to file for possible future use
        cookies = driver.get_cookies()
        with open(COOKIES_FILE, "wb") as f:
            pickle.dump(cookies, f)
        logger.info(f"Saved {len(cookies)} cookies to {COOKIES_FILE}")

        return True

    except Exception as e:
        logger.error(f"Error during login process: {str(e)}")
        return False


def sanitize_filename(name):
    # Replace spaces with underscores
    name = name.replace(' ', '_')
    # Remove characters not suitable for filenames (allow alphanumeric, underscore, hyphen)
    name = re.sub(r'[^\w\-]+', '', name)
    # Remove leading/trailing underscores/hyphens
    name = name.strip('_').strip('-')
    # Prevent empty filenames
    if not name:
        return None
    return name


def perform_login_with_credentials(driver, username, password):
    """Perform login using provided credentials."""
    try:
        # Navigate to login page
        driver.get(LOGIN_URL)

        # Wait for the page to load
        logger.info("Waiting for login page to load...")
        time.sleep(3)

        # Handle the cookie consent popup if it appears
        try:
            cookie_buttons = [
                "//button[contains(text(), 'Godkänn')]",
                "//button[@id='didomi-notice-agree-button']",
                "//button[contains(@class, 'didomi-dismiss-button')]"
            ]

            for button_selector in cookie_buttons:
                try:
                    cookie_button = WebDriverWait(driver, 5).until(
                        EC.element_to_be_clickable((By.XPATH, button_selector))
                    )
                    logger.info(
                        f"Found cookie consent button with selector: {button_selector}")
                    driver.execute_script(
                        "arguments[0].click();", cookie_button)
                    logger.info("Clicked cookie consent button")
                    time.sleep(2)
                    break
                except:
                    continue

        except Exception as e:
            logger.warning(
                f"Could not find or click cookie consent button: {str(e)}")

        # Find email field
        email_field = None
        for selector in [
            "//input[@type='email']",
            "//input[@name='email']",
            "//input[@id='input-login-mail']",
            "//input[@placeholder='Ange din e-postadress']"
        ]:
            try:
                email_field = WebDriverWait(driver, 5).until(
                    EC.presence_of_element_located((By.XPATH, selector))
                )
                logger.info(f"Found email field with selector: {selector}")
                break
            except:
                continue

        if not email_field:
            logger.error("Could not find email field")
            return False

        # Input email
        email_field.clear()
        email_field.send_keys(username)
        logger.info("Entered email")

        # Find password field
        password_field = None
        for selector in [
            "//input[@type='password']",
            "//input[@name='password']",
            "//input[@id='input-login-password']",
            "//input[@placeholder='Ange ditt lösenord']"
        ]:
            try:
                password_field = driver.find_element(By.XPATH, selector)
                logger.info(f"Found password field with selector: {selector}")
                break
            except:
                continue

        if not password_field:
            logger.error("Could not find password field")
            return False

        # Input password
        password_field.clear()
        password_field.send_keys(password)
        logger.info("Entered password")

        # Find login button
        submit_button = None
        for selector in [
            "//button[@type='submit']",
            "//button[contains(text(), 'Logga in')]",
            "//button[contains(@class, 'btn-primary')]"
        ]:
            try:
                submit_button = driver.find_element(By.XPATH, selector)
                logger.info(f"Found submit button with selector: {selector}")
                break
            except:
                continue

        if not submit_button:
            logger.error("Could not find submit button")
            return False

        # Scroll to and click the button
        driver.execute_script(
            "arguments[0].scrollIntoView(true);", submit_button)
        logger.info("Scrolled to submit button")
        time.sleep(1)

        driver.execute_script("arguments[0].click();", submit_button)
        logger.info("Clicked submit button")

        # Wait for login to complete
        time.sleep(5)

        # Check if login was successful
        success_indicators = [
            "Logga ut",
            "Min profil",
            "Mina bevakningar",
            "Mitt Booli"
        ]

        login_successful = False
        for indicator in success_indicators:
            if indicator in driver.page_source:
                login_successful = True
                logger.info(
                    f"Login successful, found indicator: '{indicator}'")
                break

        if not login_successful:
            logger.error("Login appears to have failed")
            return False

        # Save cookies to file for possible future use
        cookies = driver.get_cookies()
        with open(COOKIES_FILE, "wb") as f:
            pickle.dump(cookies, f)
        logger.info(f"Saved {len(cookies)} cookies to {COOKIES_FILE}")

        return True

    except Exception as e:
        logger.error(f"Error during login process: {str(e)}")
        return False


def detect_and_handle_login(driver, username, password):
    """Detect if a login form is present and automatically re-authenticate."""
    try:
        # Check for various login form indicators
        login_indicators = [
            "//input[@type='email']",
            "//input[@name='email']", 
            "//input[@id='input-login-mail']",
            "//input[@placeholder='Ange din e-postadress']",
            "//form[contains(@action, 'login')]",
            "//div[contains(@class, 'login')]",
            "//h1[contains(text(), 'Logga in')]",
            "//h2[contains(text(), 'Logga in')]"
        ]
        
        login_form_detected = False
        for indicator in login_indicators:
            try:
                elements = driver.find_elements(By.XPATH, indicator)
                if elements:
                    login_form_detected = True
                    logger.info(f"Login form detected with indicator: {indicator}")
                    break
            except:
                continue
        
        if not login_form_detected:
            return False  # No login form found, session is still valid
        
        logger.info("Login form detected - session expired, re-authenticating...")
        
        # Perform login using the new function with credentials
        success = perform_login_with_credentials(driver, username, password)
        
        if success:
            logger.info("Re-authentication successful")
            return True
        else:
            logger.error("Re-authentication failed")
            return False
            
    except Exception as e:
        logger.error(f"Error during login detection/handling: {str(e)}")
        return False


def download_pdf(driver, brf_id, username=None, password=None):
    """Download the Energideklaration PDF for a specific BRF."""
    try:
        # Navigate to the BRF page
        brf_url = BRF_URL_PATTERN.format(brf_id)
        logger.info(f"Navigating to BRF page: {brf_url}")
        driver.get(brf_url)
        time.sleep(3)

        # Check for login form and re-authenticate if needed
        if username and password:
            if detect_and_handle_login(driver, username, password):
                # Re-navigate to the BRF page after re-authentication
                logger.info("Re-navigating to BRF page after re-authentication")
                driver.get(brf_url)
                time.sleep(3)

        # Find BRF Name for filename
        brf_name = None
        try:
            heading_element = driver.find_element(By.XPATH, "//h1")
            brf_name_raw = heading_element.text.strip()
            if brf_name_raw:
                brf_name = sanitize_filename(brf_name_raw)
                if brf_name:
                    logger.info(
                        f"Found BRF name: {brf_name_raw} -> {brf_name}")
                else:
                    logger.warning(
                        f"Could not create a valid filename from heading: {brf_name_raw}")
            else:
                logger.warning("Found H1 tag but it was empty.")
        except Exception as e:
            logger.warning(
                f"Could not find H1 tag to extract BRF name: {str(e)}")

        # Construct the target filename
        if brf_name:
            filename = f"{brf_id}-{brf_name}.pdf"
        else:
            logger.warning(
                f"Falling back to default filename for BRF {brf_id}")
            filename = f"energideklaration_brf_{brf_id}.pdf"

        target_filepath = os.path.join(OUTPUT_DIR, filename)
        logger.info(f"Target filename: {filename}")

        # Check if this is a valid BRF page - use multiple indicators
        valid_indicators = [
            "Bostadsrättsförening",
            "Föreningens ekonomi",
            "Dokument",
            "BRF",
            "Byggår"
        ]

        is_valid_brf = False
        for indicator in valid_indicators:
            if indicator in driver.page_source:
                is_valid_brf = True
                logger.info(
                    f"Valid BRF page detected with indicator: {indicator}")
                break

        if not is_valid_brf:
            logger.info(f"BRF {brf_id} does not exist or is not accessible")
            return False

        # Now check for the Documents section
        try:
            # Scroll down to see more of the page
            driver.execute_script("window.scrollBy(0, 500)")
            time.sleep(1)

            # Look for the "Dokument" heading or section
            doc_selectors = [
                "//h2[@id='dokument']",
                "//section//h2[contains(text(), 'Dokument')]",
                "//*[contains(text(), 'Dokument')]//ancestor::section",
                "//h2[contains(text(), 'Dokument')]"
            ]

            doc_section = None
            for selector in doc_selectors:
                try:
                    elements = driver.find_elements(By.XPATH, selector)
                    if elements:
                        doc_section = elements[0]
                        logger.info(
                            f"Found Documents section with selector: {selector}")
                        # Scroll to the documents section
                        driver.execute_script(
                            "arguments[0].scrollIntoView(true);", doc_section)
                        logger.info("Scrolled to Documents section")
                        time.sleep(1)
                        break
                except:
                    continue

            # If we didn't find a specific documents section, still proceed
            if not doc_section:
                logger.info(
                    "No specific Documents section found, continuing search")
        except Exception as e:
            logger.warning(f"Error finding Documents section: {str(e)}")

        # Look for any mentions of Energideklaration on the page
        energi_elements = driver.find_elements(
            By.XPATH, "//*[contains(text(), 'Energideklaration')]")
        if not energi_elements:
            logger.warning(
                f"No mention of Energideklaration found for BRF {brf_id}")
            return False

        logger.info(
            f"Found {len(energi_elements)} mentions of Energideklaration")

        # Try to find a download link near any Energideklaration mention
        download_link = None

        # First approach: Look for energideklaration rows
        energi_row_selectors = [
            "//h3[text()='Energideklaration']/ancestor::div[contains(@class, 'group')]",
            "//h3[text()='Energideklaration']/ancestor::li",
            "//div[contains(text(), 'Energideklaration')]/ancestor::div[contains(@class, 'group')]",
            "//li/div/div/h3[text()='Energideklaration']/.."
        ]

        energi_row = None
        for selector in energi_row_selectors:
            try:
                elements = driver.find_elements(By.XPATH, selector)
                if elements:
                    energi_row = elements[0]
                    logger.info(
                        f"Found Energideklaration section with selector: {selector}")
                    break
            except:
                continue

        # If we found an energideklaration row
        if energi_row:
            # Check if we need to log in to see the document
            login_links = energi_row.find_elements(
                By.XPATH, ".//a[contains(text(), 'Logga in')]")
            if login_links:
                logger.info(
                    "Found 'Logga in' link in the Energideklaration row")
                
                # Click the login link
                driver.execute_script("arguments[0].click();", login_links[0])
                logger.info("Clicked 'Logga in' link")
                time.sleep(3)
                
                # Check if we need to re-authenticate
                if username and password:
                    if detect_and_handle_login(driver, username, password):
                        # Re-navigate to the BRF page after re-authentication
                        logger.info("Re-navigating to BRF page after re-authentication")
                        driver.get(brf_url)
                        time.sleep(3)
                        
                        # Find the Energideklaration row again
                        for selector in energi_row_selectors:
                            try:
                                elements = driver.find_elements(By.XPATH, selector)
                                if elements:
                                    energi_row = elements[0]
                                    logger.info(
                                        f"Found Energideklaration section again with selector: {selector}")
                                    break
                            except:
                                continue
                else:
                    # Navigate back to the BRF page (original behavior)
                    driver.get(brf_url)
                    time.sleep(3)

                    # Find the Energideklaration row again
                    for selector in energi_row_selectors:
                        try:
                            elements = driver.find_elements(By.XPATH, selector)
                            if elements:
                                energi_row = elements[0]
                                logger.info(
                                    f"Found Energideklaration section again with selector: {selector}")
                                break
                        except:
                            continue

            # Now look for the download link in the energi_row
            download_selectors = [
                ".//a[contains(text(), 'Ladda ner')]",
                ".//a[contains(@aria-label, 'Ladda ner')]",
                ".//a[contains(@class, 'hover:text-content-brand')]",
                ".//a[contains(@class, 'standard-transition')]",
                ".//a"  # As a last resort, try any link in the row
            ]

            for selector in download_selectors:
                try:
                    links = energi_row.find_elements(By.XPATH, selector)
                    if links:
                        for link in links:
                            # Check if it looks like a download link
                            link_text = link.text.strip() if link.text else ""
                            if "Ladda ner" in link_text or link_text == "":
                                download_link = link
                                logger.info(
                                    f"Found download link: {link_text if link_text else 'unnamed link'}")
                                break
                        if download_link:
                            break
                except:
                    continue

        # If we didn't find a download link in the energi_row, look more broadly
        if not download_link:
            # Try to find any download link related to Energideklaration
            broader_selectors = [
                "//h3[contains(text(), 'Energideklaration')]/following::a[contains(text(), 'Ladda ner')]",
                "//div[contains(text(), 'Energideklaration')]/following::a",
                "//a[contains(@aria-label, 'Ladda ner energideklaration')]",
                "//li[contains(.//text(), 'Energideklaration')]//a"
            ]

            for selector in broader_selectors:
                try:
                    links = driver.find_elements(By.XPATH, selector)
                    if links:
                        download_link = links[0]
                        logger.info(
                            f"Found download link with broader selector: {selector}")
                        break
                except:
                    continue

        # If we still don't have a download link, try one more approach
        if not download_link:
            # Look for any anchor tags with "Ladda ner" text
            ladda_ner_links = driver.find_elements(
                By.XPATH, "//a[contains(text(), 'Ladda ner')]")
            if ladda_ner_links:
                # Look for one that might be related to Energideklaration
                for link in ladda_ner_links:
                    parent_text = ""
                    try:
                        # Try to get text from parent elements
                        parent = link.find_element(By.XPATH, "./..")
                        parent_text = parent.text
                    except:
                        pass

                    if "energi" in parent_text.lower() or "deklaration" in parent_text.lower():
                        download_link = link
                        logger.info(
                            f"Found download link with parent text: {parent_text}")
                        break

        # If we still don't have a download link, we can't download
        if not download_link:
            logger.warning(f"No download link found for BRF {brf_id}")
            return False

        # Now try to download the PDF
        try:
            # Get the href attribute
            href = download_link.get_attribute('href')
            if not href:
                logger.warning("Download link has no href attribute")
                return False

            logger.info(f"Downloading PDF from: {href}")

            # Get list of existing files before download
            existing_files = set(os.listdir(OUTPUT_DIR))
            
            # Click the download link
            driver.execute_script("arguments[0].click();", download_link)
            logger.info("Clicked download link")

            # Wait for download to complete with better detection
            max_wait_time = 30  # Maximum wait time in seconds
            wait_interval = 2   # Check every 2 seconds
            waited_time = 0
            
            while waited_time < max_wait_time:
                time.sleep(wait_interval)
                waited_time += wait_interval
                
                # Check for new files
                current_files = set(os.listdir(OUTPUT_DIR))
                new_files = current_files - existing_files
                
                # Look for PDF files that were just created
                new_pdf_files = [f for f in new_files if f.endswith('.pdf')]
                
                if new_pdf_files:
                    # Find the most recently created PDF file
                    latest_pdf = max(new_pdf_files, key=lambda f: os.path.getctime(os.path.join(OUTPUT_DIR, f)))
                    latest_filepath = os.path.join(OUTPUT_DIR, latest_pdf)
                    
                    # Verify it's actually a PDF file and not empty
                    if os.path.getsize(latest_filepath) > 1000:  # At least 1KB
                        try:
                            # Rename to target filename
                            os.rename(latest_filepath, target_filepath)
                            logger.info(f"Successfully downloaded and renamed PDF for BRF {brf_id}: {filename}")
                            return True
                        except Exception as e:
                            logger.warning(f"Could not rename file {latest_pdf} to {filename}: {str(e)}")
                            # If rename fails, still consider it a success if the file exists
                            if os.path.exists(latest_filepath):
                                logger.info(f"Download successful but rename failed for BRF {brf_id}. File: {latest_pdf}")
                                return True
                            return False
                    else:
                        logger.warning(f"Downloaded file {latest_pdf} is too small, may be corrupted")
                        continue
                
                # Check if target file already exists (download completed)
                if os.path.exists(target_filepath):
                    logger.info(f"Target file already exists for BRF {brf_id}: {filename}")
                    return True

            # If we get here, download timed out
            logger.warning(f"PDF download timed out for BRF {brf_id} after {max_wait_time} seconds")
            return False

        except Exception as e:
            logger.error(f"Error during PDF download: {str(e)}")
            return False

    except Exception as e:
        logger.error(f"Error in download_pdf for BRF {brf_id}: {str(e)}")
        return False


def load_saved_data(filename, default_value=None):
    """Load data from a JSON file with a default fallback."""
    if default_value is None:
        default_value = []

    if os.path.exists(filename):
        try:
            with open(filename, 'r') as f:
                data = json.load(f)
                # Ensure it's a list, handle potential dict case from older valid_urls.json
                if isinstance(data, dict) and 'valid_brf_ids' in data:
                    return data['valid_brf_ids']
                elif isinstance(data, list):
                    return data
                else:
                    logger.warning(
                        f"Unexpected data format in {filename}, using default value.")
                    save_to_json(default_value, filename)
                    return default_value
        except json.JSONDecodeError:
            logger.warning(f"Error decoding {filename}, using default value")
            # Create an empty file to prevent future errors
            save_to_json(default_value, filename)
            return default_value
    else:
        # Create an empty file if it doesn't exist
        save_to_json(default_value, filename)
        return default_value


def save_to_json(data, filename):
    """Save data to a JSON file."""
    with open(filename, 'w') as f:
        json.dump(data, f, indent=4)


def load_successful_downloads():
    """Load the list of successfully downloaded BRF IDs."""
    return load_saved_data(SUCCESSFUL_DOWNLOADS_FILE)


def load_failed_downloads():
    """Load the list of failed BRF IDs."""
    return load_saved_data(FAILED_DOWNLOADS_FILE)


def save_successful_downloads(completed_brfs):
    """Save the list of successfully downloaded BRF IDs."""
    save_to_json(completed_brfs, SUCCESSFUL_DOWNLOADS_FILE)


def save_failed_downloads(attempted_brfs):
    """Save the list of failed BRF IDs."""
    save_to_json(attempted_brfs, FAILED_DOWNLOADS_FILE)


def load_failed_retrys():
    """Load the list of failed retry BRF IDs."""
    return load_saved_data(FAILED_RETRYS_FILE)


def save_failed_retrys(attempted_brfs):
    """Save the list of failed retry BRF IDs."""
    save_to_json(attempted_brfs, FAILED_RETRYS_FILE)


def show_status_report(successful_downloads, failed_downloads, failed_retrys):
    """Show a comprehensive status report of all tracking files."""
    print("\n" + "="*60)
    print("STATUS REPORT - All Tracking Files")
    print("="*60)
    
    # Counts
    successful_count = len(successful_downloads)
    failed_count = len(failed_downloads)
    failed_retry_count = len(failed_retrys)
    total_tracked = successful_count + failed_count + failed_retry_count
    
    print(f"📊 SUMMARY:")
    print(f"   ✅ Successful downloads: {successful_count}")
    print(f"   ❌ Failed downloads (not retried): {failed_count}")
    print(f"   🔄 Failed retries: {failed_retry_count}")
    print(f"   📈 Total tracked IDs: {total_tracked}")
    
    # Check for duplicates
    all_ids = set(successful_downloads + failed_downloads + failed_retrys)
    total_unique = len(all_ids)
    
    if total_unique == total_tracked:
        print(f"   ✅ No duplicates found - all {total_tracked} IDs are unique")
    else:
        print(f"   ⚠️  DUPLICATES DETECTED!")
        print(f"      Expected {total_tracked} IDs, found {total_unique} unique IDs")
        print(f"      {total_tracked - total_unique} duplicates found")
    
    # Show some examples from each list
    if successful_downloads:
        print(f"\n📋 Sample successful downloads (first 5): {successful_downloads[:5]}")
    if failed_downloads:
        print(f"📋 Sample failed downloads (first 5): {failed_downloads[:5]}")
    if failed_retrys:
        print(f"📋 Sample failed retries (first 5): {failed_retrys[:5]}")
    
    print("="*60)


# Added function to load valid BRF IDs
def load_valid_brfs():
    """Load the list of valid BRF IDs from valid_urls.json."""
    return load_saved_data(VALID_URLS_FILE)


def test_download(driver, brf_id, successful_downloads, failed_downloads, username=None, password=None):
    """Test the download with a specific BRF ID and update tracking lists."""
    logger.info(f"Testing download with BRF ID: {brf_id}")

    # Try to download
    success = download_pdf(driver, brf_id, username, password)

    if success:
        # Add to successful downloads if download succeeds
        if brf_id not in successful_downloads:
            successful_downloads.append(brf_id)
            save_successful_downloads(successful_downloads)
        logger.info(f"Successfully tested download with BRF {brf_id}")
        return True
    else:
        # Add to failed downloads if download fails
        if brf_id not in failed_downloads:
            failed_downloads.append(brf_id)
            save_failed_downloads(failed_downloads)
        logger.warning(f"BRF {brf_id} failed to download. Added to failed list.")
        return False





def cleanup_tracking_files():
    """Clean up tracking files by removing IDs that don't have corresponding PDF files."""
    logger.info("Starting cleanup of tracking files...")
    
    # Load tracking data
    successful_downloads = load_successful_downloads()
    failed_downloads = load_failed_downloads()
    failed_retrys = load_failed_retrys()
    
    # Get list of actual PDF files
    if not os.path.exists(OUTPUT_DIR):
        logger.warning(f"Output directory {OUTPUT_DIR} does not exist")
        return
    
    pdf_files = [f for f in os.listdir(OUTPUT_DIR) if f.endswith('.pdf')]
    logger.info(f"Found {len(pdf_files)} PDF files in directory")
    
    # Extract BRF IDs from filenames
    existing_brf_ids = set()
    for filename in pdf_files:
        # Extract BRF ID from filename (format: ID-BRF_NAME.pdf)
        if '-' in filename:
            try:
                brf_id = int(filename.split('-')[0])
                existing_brf_ids.add(brf_id)
            except ValueError:
                continue
    
    logger.info(f"Found {len(existing_brf_ids)} BRF IDs from existing PDF files")
    
    # Check which successful downloads actually have files
    missing_files = []
    valid_successful = []
    
    for brf_id in successful_downloads:
        if brf_id in existing_brf_ids:
            valid_successful.append(brf_id)
        else:
            missing_files.append(brf_id)
    
    if missing_files:
        logger.warning(f"Found {len(missing_files)} successful downloads without corresponding PDF files: {missing_files}")
        
        # Remove missing files from successful downloads
        successful_downloads = valid_successful
        save_successful_downloads(successful_downloads)
        
        # Add missing files to failed downloads for retry
        for brf_id in missing_files:
            if brf_id not in failed_downloads:
                failed_downloads.append(brf_id)
        save_failed_downloads(failed_downloads)
        
        logger.info(f"Cleaned up tracking files. {len(valid_successful)} valid successful downloads, {len(missing_files)} moved to failed downloads")
    else:
        logger.info("All successful downloads have corresponding PDF files")
    
    return missing_files





def main():
    """Main function to run the scraper."""
    logger.info("Starting Advanced Booli.se Energideklaration PDF scraper")

    # Load credentials for re-authentication
    username, password = load_credentials()
    if not username or not password:
        logger.error("Failed to load credentials. Exiting.")
        return

    # Initialize the browser
    driver = setup_browser()

    try:
        # Load tracking lists
        successful_downloads = load_successful_downloads()
        failed_downloads = load_failed_downloads()
        failed_retrys = load_failed_retrys()
        logger.info(
            f"Loaded {len(successful_downloads)} successful downloads, {len(failed_downloads)} failed downloads, and {len(failed_retrys)} failed retrys")

        # Login to Booli
        if not login_with_selenium(driver):
            logger.error("Failed to login. Exiting.")
            driver.quit()
            return

        # Ask user for the source of BRF IDs
        print("\nChoose your BRF source:")
        print("1. Process BRFs from 'valid_urls.json' file")
        print("2. Process BRFs from 'valid_urls.json' starting from a specific BRF ID")
        print("3. Process BRFs from 'valid_urls.json' with starting index and amount")
        print("4. Process BRFs from 'failed_downloads.json'")
        print("5. Specify a range manually")
        print("6. Test download with a known BRF ID")
        print("7. Show status of all tracking files")
        print("8. Clean up tracking files")
        print("9. Exit")
        
        source_choice = input("Enter your choice (1/2/3/4/5/6/7/8/9): ").strip()

        # Handle test option (6)
        if source_choice == '6':
            logger.info(f"Testing download with BRF ID: {TEST_BRF_ID}")
            test_success = test_download(
                driver, TEST_BRF_ID, successful_downloads, failed_downloads, username, password)

            if not test_success:
                user_input = input(
                    f"Test download failed for BRF {TEST_BRF_ID}. Continue with the script? (y/n): ").lower()
                if user_input != 'y':
                    logger.info("User chose to exit after failed test")
                    driver.quit()
                    return
            else:
                logger.info(f"Successfully tested download with BRF {TEST_BRF_ID}")
            
            # Reload lists in case they were updated
            successful_downloads = load_successful_downloads()
            failed_downloads = load_failed_downloads()
            failed_retrys = load_failed_retrys()
            
            # Ask if user wants to continue with more BRFs
            user_input = input(
                "Do you want to continue with processing more BRFs? (y/n): ").lower()
            if user_input != 'y':
                logger.info("User chose to exit after test")
                driver.quit()
                return
            
            # Show menu again
            print("\nChoose your BRF source:")
            print("1. Process BRFs from 'valid_urls.json' file")
            print("2. Process BRFs from 'valid_urls.json' starting from a specific BRF ID")
            print("3. Process BRFs from 'valid_urls.json' with starting index and amount")
            print("4. Process BRFs from 'failed_downloads.json'")
            print("5. Specify a range manually")
            print("6. Test download with a known BRF ID")
            print("7. Show status of all tracking files")
            print("8. Clean up tracking files")
            print("9. Exit")
            
            source_choice = input("Enter your choice (1/2/3/4/5/6/7/8/9): ").strip()

        # Handle status check option (7)
        if source_choice == '7':
            show_status_report(successful_downloads, failed_downloads, failed_retrys)
            driver.quit()
            return

        # Handle cleanup option (8)
        if source_choice == '8':
            logger.info("User chose to clean up tracking files")
            missing_files = cleanup_tracking_files()
            if missing_files:
                print(f"\n✅ Cleanup completed!")
                print(f"   - Removed {len(missing_files)} missing files from successful downloads")
                print(f"   - Added {len(missing_files)} missing files to failed downloads for retry")
                print(f"   - You can now use option 4 to retry the failed downloads")
            else:
                print("\n✅ No cleanup needed - all tracking files are consistent")
            driver.quit()
            return

        # Handle exit option (9)
        if source_choice == '9':
            logger.info("User chose to exit")
            driver.quit()
            return

        brf_ids_to_iterate = []
        if source_choice == '1':
            # Original file processing
            valid_brfs = load_valid_brfs()
            if not valid_brfs:
                logger.warning(
                    f"{VALID_URLS_FILE} is empty or not found. Please specify a range.")
                source_choice = '5'  # Fallback to range
            else:
                logger.info(
                    f"Loaded {len(valid_brfs)} IDs from {VALID_URLS_FILE}")
                try:
                    # Ask how many *new attempts* the user wants
                    num_to_process_str = input(
                        f"How many of the {len(valid_brfs)} BRFs from '{VALID_URLS_FILE}' do you want to *attempt* to process? (Enter 0 for all): ")
                    target_new_attempts = int(num_to_process_str)

                    # We will iterate through all available new BRFs from the file
                    # and stop after the target number of attempts is reached.
                    brf_ids_to_iterate = valid_brfs
                    logger.info(
                        f"Will attempt to process up to {target_new_attempts if target_new_attempts > 0 else 'all'} new BRFs from the file.")

                except ValueError:
                    logger.error("Invalid number entered. Exiting.")
                    driver.quit()
                    return

        elif source_choice == '2':
            # Process BRFs from valid_urls.json starting from a specific BRF ID
            valid_brfs = load_valid_brfs()
            if not valid_brfs:
                logger.warning(
                    f"{VALID_URLS_FILE} is empty or not found. Please specify a range.")
                source_choice = '5'  # Fallback to range
            else:
                logger.info(
                    f"Loaded {len(valid_brfs)} IDs from {VALID_URLS_FILE}")
                try:
                    # Ask for starting BRF ID
                    start_brf_id = int(input("Enter the starting BRF ID: "))
                    
                    # Find the index of the starting BRF ID
                    try:
                        start_index = valid_brfs.index(start_brf_id)
                        logger.info(f"Found BRF ID {start_brf_id} at index {start_index}")
                    except ValueError:
                        logger.error(f"BRF ID {start_brf_id} not found in valid_urls.json")
                        driver.quit()
                        return
                    
                    # Ask for count
                    max_count = len(valid_brfs) - start_index
                    count_str = input(
                        f"Enter how many BRFs to process (max {max_count}): ")
                    count = int(count_str)
                    
                    if count <= 0 or count > max_count:
                        logger.error(f"Invalid count. Must be between 1 and {max_count}")
                        driver.quit()
                        return
                    
                    # Get the subset of BRF IDs
                    brf_ids_to_iterate = valid_brfs[start_index:start_index + count]
                    target_new_attempts = 0  # Process all in the selected range
                    logger.info(
                        f"Will process BRF IDs starting from {start_brf_id} ({count} BRFs)")

                except ValueError:
                    logger.error("Invalid number entered. Exiting.")
                    driver.quit()
                    return

        elif source_choice == '3':
            # Process BRFs from valid_urls.json with starting index and amount
            valid_brfs = load_valid_brfs()
            if not valid_brfs:
                logger.warning(
                    f"{VALID_URLS_FILE} is empty or not found. Please specify a range.")
                source_choice = '5'  # Fallback to range
            else:
                logger.info(
                    f"Loaded {len(valid_brfs)} IDs from {VALID_URLS_FILE}")
                try:
                    # Ask for starting index
                    start_index = int(input(f"Enter the starting index (0-{len(valid_brfs)-1}): "))
                    
                    if start_index < 0 or start_index >= len(valid_brfs):
                        logger.error(f"Invalid starting index. Must be between 0 and {len(valid_brfs)-1}")
                        driver.quit()
                        return
                    
                    # Ask for amount
                    max_amount = len(valid_brfs) - start_index
                    amount_str = input(
                        f"Enter how many BRFs to process (max {max_amount}): ")
                    amount = int(amount_str)
                    
                    if amount <= 0 or amount > max_amount:
                        logger.error(f"Invalid amount. Must be between 1 and {max_amount}")
                        driver.quit()
                        return
                    
                    # Get the subset of BRF IDs
                    brf_ids_to_iterate = valid_brfs[start_index:start_index + amount]
                    target_new_attempts = 0  # Process all in the selected range
                    logger.info(
                        f"Will process BRF IDs starting from index {start_index} ({amount} BRFs)")

                except ValueError:
                    logger.error("Invalid number entered. Exiting.")
                    driver.quit()
                    return

        elif source_choice == '4':
            # Process BRFs from failed_downloads.json
            if not failed_downloads:
                logger.warning(
                    f"{FAILED_DOWNLOADS_FILE} is empty or not found.")
                driver.quit()
                return
            else:
                logger.info(
                    f"Loaded {len(failed_downloads)} failed BRF IDs from {FAILED_DOWNLOADS_FILE}")
                try:
                    # Ask how many failed BRFs to retry
                    num_to_retry_str = input(
                        f"How many of the {len(failed_downloads)} failed BRFs do you want to retry? (Enter 0 for all): ")
                    target_new_attempts = int(num_to_retry_str)

                    # We will iterate through all failed BRFs
                    brf_ids_to_iterate = failed_downloads.copy()
                    logger.info(
                        f"Will retry up to {target_new_attempts if target_new_attempts > 0 else 'all'} failed BRFs.")

                except ValueError:
                    logger.error("Invalid number entered. Exiting.")
                    driver.quit()
                    return

        elif source_choice == '5':  # Handles both '5' input and fallback
            try:
                start_id = int(input("Enter the starting BRF ID: "))
                max_brfs_input = int(
                    input(f"How many BRFs do you want to process (max {MAX_BRFS})? "))
                max_brfs_to_process = min(max_brfs_input, MAX_BRFS)
                # When using range, we don't know beforehand which are new/attempted,
                # so we just generate the list and filter inside the loop.
                brf_ids_to_iterate = list(
                    range(start_id, start_id + max_brfs_to_process))
                target_new_attempts = 0  # Process all in the generated range
                logger.info(
                    f"Will process BRF IDs in the range {start_id} to {start_id + max_brfs_to_process - 1}")
            except ValueError:
                logger.error("Invalid number entered for range. Exiting.")
                driver.quit()
                return

        # If no valid source chosen or error occurred
        if not brf_ids_to_iterate and source_choice not in ['1', '2', '3', '4', '5', '6', '7', '8', '9']:
            logger.error(
                "Invalid source choice. Please enter '1', '2', '3', '4', '5', '6', '7', '8', or '9'. Exiting.")
            driver.quit()
            return
        elif not brf_ids_to_iterate and source_choice in ['1', '2', '3', '4', '5']:
            logger.info("No BRF IDs selected for processing. Exiting.")
            driver.quit()
            return

        processed_count = 0  # Tracks successful downloads this run
        attempts_this_run = 0  # Tracks attempts on new IDs this run

        # Process BRFs
        for brf_id in brf_ids_to_iterate:
            # Ensure brf_id is an integer
            try:
                brf_id = int(brf_id)
            except (ValueError, TypeError):
                logger.warning(f"Skipping invalid BRF ID: {brf_id}")
                continue

            # For failed downloads retry (option 4), we want to retry even if they were previously successful
            # For all other options, skip if already successfully downloaded
            if source_choice != '4' and brf_id in successful_downloads:
                logger.info(f"BRF {brf_id} already successfully downloaded, skipping")
                continue

            # For failed downloads retry (option 4), we want to retry them
            # For all other options, skip if already failed in a previous run
            if source_choice != '4' and brf_id in failed_downloads:
                logger.info(f"BRF {brf_id} already failed, skipping")
                continue

            # Skip if already in failed_retrys (these have been retried and failed)
            if brf_id in failed_retrys:
                logger.info(f"BRF {brf_id} already failed during retry, skipping")
                continue

            # If we reach here, this is a new BRF ID to attempt in this run.

            # Check if we have reached the target number of attempts for this run (if applicable)
            if target_new_attempts > 0 and attempts_this_run >= target_new_attempts:
                logger.info(
                    f"Reached target number of attempts ({target_new_attempts}). Stopping.")
                break

            logger.info(
                f"--- Attempting BRF {brf_id} (Attempt {attempts_this_run + 1}{f'/{target_new_attempts}' if target_new_attempts > 0 else ''}) ---")

            # Try to download
            success = download_pdf(driver, brf_id, username, password)
            attempts_this_run += 1  # Increment attempt counter for this run

            if success:
                processed_count += 1  # Increment success counter
                if brf_id not in successful_downloads:
                    successful_downloads.append(brf_id)
                    save_successful_downloads(successful_downloads)
                # If this was a retry of a failed download, remove it from failed list
                if source_choice == '4' and brf_id in failed_downloads:
                    failed_downloads.remove(brf_id)
                    save_failed_downloads(failed_downloads)
                logger.info(
                    f"Successfully processed BRF {brf_id} (Total successes this run: {processed_count})")
            else:
                # Handle failed downloads based on source
                if source_choice == '4':
                    # This is a retry attempt that failed - move from failed_downloads to failed_retrys
                    if brf_id in failed_downloads:
                        failed_downloads.remove(brf_id)
                        save_failed_downloads(failed_downloads)
                    if brf_id not in failed_retrys:
                        failed_retrys.append(brf_id)
                        save_failed_retrys(failed_retrys)
                    logger.warning(f"Retry failed for BRF {brf_id} - moved from failed_downloads to failed_retrys")
                else:
                    # This is a new attempt that failed - add to failed_downloads
                    if brf_id not in failed_downloads:
                        failed_downloads.append(brf_id)
                        save_failed_downloads(failed_downloads)
                    logger.warning(f"Failed to download PDF for BRF {brf_id}")

            # Add a random delay between requests
            time.sleep(random.uniform(1, 3))

        logger.info(
            f"Scraping completed. Attempted {attempts_this_run} new BRFs, successfully downloaded {processed_count}.")

    finally:
        # Clean up
        driver.quit()


if __name__ == "__main__":
    main()
