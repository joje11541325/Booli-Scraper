import requests
import json
import os
import time
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
import random
import sys

# --- Configuration ---
BASE_BRF_URL_PATTERN = "https://www.booli.se/bostadsrattsforening/{}"
OUTPUT_FILE = "valid_urls.json"
MAX_WORKERS = 10     # Number of concurrent checks.
REQUEST_TIMEOUT = 10  # Seconds to wait for a response

# Batch processing configuration
BATCH_SIZE = 500  # Number of URLs to process in one batch
INTER_BATCH_DELAY_SECONDS = 1  # Pause between batches

# Tiered pause durations (in seconds) for 202 status code retries
# Pause before 1st, 2nd, 3rd, 4th, 5th retry after an initial 202
PAUSES_FOR_202 = [240, 300, 600, 1200, 2400]  # Updated
MAX_202_RETRIES = len(PAUSES_FOR_202)  # Will be 5

# Headers to mimic a browser
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Referer": "https://www.booli.se/",
    "DNT": "1",
}

# --- Logging Setup ---
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(threadName)s - %(message)s',
    handlers=[
        logging.FileHandler("url_validator.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("url_validator")

# --- Helper Functions ---


def load_json_data(filename, default_value=None):
    if default_value is None:
        default_value = []
    if os.path.exists(filename):
        try:
            with open(filename, 'r') as f:
                return json.load(f)
        except json.JSONDecodeError:
            logger.warning(
                f"Error decoding {filename}, starting with an empty list.")
            save_json_data(default_value, filename)
            return default_value
    else:
        save_json_data(default_value, filename)
        return default_value


def save_json_data(data, filename):
    unique_sorted_data = sorted(list(set(data)))
    with open(filename, 'w') as f:
        json.dump(unique_sorted_data, f, indent=4)


def check_brf_url(session, brf_id):
    url = BASE_BRF_URL_PATTERN.format(brf_id)
    is_valid = False
    max_initial_request_retries = 2
    status_resolved = False
    current_initial_attempt = 0

    while current_initial_attempt <= max_initial_request_retries and not status_resolved:
        current_initial_attempt += 1
        try:
            logger.debug(
                f"Initial attempt {current_initial_attempt} for BRF {brf_id} ({url})")
            response = session.get(
                url, headers=HEADERS, timeout=REQUEST_TIMEOUT, allow_redirects=True)
            status_code = response.status_code

            if status_code == 200:
                is_valid = True
                logger.info(f"BRF {brf_id} ({url}) is VALID (Status: 200)")
                status_resolved = True
            elif status_code == 404:
                logger.info(
                    f"BRF {brf_id} ({url}) returned status: 404 (Not Found)")
                is_valid = False
                status_resolved = True
            elif status_code in [403, 429]:
                logger.error(
                    f"BRF {brf_id} ({url}) returned status: {status_code}. Marking failed.")
                is_valid = False
                status_resolved = True
            elif status_code == 202:
                logger.warning(
                    f"BRF {brf_id} ({url}) returned 202 on initial attempt. Initiating tiered retry sequence.")
                status_resolved = True

                # Loop will now run up to 5 times
                for retry_count_202 in range(MAX_202_RETRIES):
                    pause_duration = PAUSES_FOR_202[retry_count_202]
                    logger.info(
                        f"Pausing for {pause_duration}s for BRF {brf_id} (202 retry {retry_count_202 + 1}/{MAX_202_RETRIES}).")
                    time.sleep(pause_duration)

                    logger.info(
                        f"Retrying BRF {brf_id} ({url}) after pause (202 retry {retry_count_202 + 1}).")
                    try:
                        response_after_pause = session.get(
                            url, headers=HEADERS, timeout=REQUEST_TIMEOUT, allow_redirects=True)
                        status_after_pause = response_after_pause.status_code

                        if status_after_pause == 200:
                            is_valid = True
                            logger.info(
                                f"BRF {brf_id} ({url}) is VALID (Status: 200) after 202 retry {retry_count_202 + 1}.")
                            break
                        elif status_after_pause == 404:
                            logger.info(
                                f"BRF {brf_id} ({url}) returned 404 after 202 retry {retry_count_202 + 1}. Marking invalid.")
                            is_valid = False
                            break
                        elif status_after_pause == 202:
                            if retry_count_202 == MAX_202_RETRIES - 1:  # True on the 5th retry if still 202
                                logger.critical(
                                    f"CRITICAL: BRF {brf_id} ({url}) still returned 202 after {MAX_202_RETRIES} retries "
                                    f"with pauses. Last pause was {pause_duration}s. SCRIPT STOPPING.")
                                sys.exit(
                                    f"Stopping script: BRF {brf_id} ({url}) retried {MAX_202_RETRIES} times for 202 without success.")
                            else:
                                logger.warning(
                                    f"BRF {brf_id} ({url}) still 202 after retry {retry_count_202 + 1}. Continuing to next 202 pause.")
                        else:
                            logger.error(
                                f"BRF {brf_id} ({url}) returned {status_after_pause} after 202 retry {retry_count_202 + 1}. Marking failed.")
                            is_valid = False
                            break
                    except requests.exceptions.Timeout:
                        logger.warning(
                            f"BRF {brf_id} ({url}) timed out during 202 retry {retry_count_202 + 1}. Marking failed.")
                        is_valid = False
                        break
                    except requests.exceptions.RequestException as e_pause:
                        logger.warning(
                            f"BRF {brf_id} ({url}) request failed during 202 retry {retry_count_202 + 1}: {e_pause}. Marking failed.")
                        is_valid = False
                        break
                    except Exception as e_generic_pause:
                        logger.error(
                            f"BRF {brf_id} ({url}) unexpected error during 202 retry {retry_count_202 + 1}: {e_generic_pause}. Marking failed.")
                        is_valid = False
                        break
            else:
                logger.info(
                    f"BRF {brf_id} ({url}) returned status: {status_code}. Marking as invalid.")
                is_valid = False
                status_resolved = True

        except requests.exceptions.Timeout:
            logger.warning(
                f"BRF {brf_id} ({url}) timed out on initial attempt {current_initial_attempt}/{max_initial_request_retries + 1}.")
            if current_initial_attempt > max_initial_request_retries:
                logger.error(
                    f"BRF {brf_id} ({url}) failed initial attempts after {max_initial_request_retries+1} retries due to timeout.")
                is_valid = False
                status_resolved = True
            else:
                time.sleep(2 * current_initial_attempt)
        except requests.exceptions.RequestException as e:
            logger.warning(
                f"BRF {brf_id} ({url}) request failed on initial attempt {current_initial_attempt}: {e}.")
            if current_initial_attempt > max_initial_request_retries:
                logger.error(
                    f"BRF {brf_id} ({url}) failed initial attempts after {max_initial_request_retries+1} retries due to RequestException: {e}")
                is_valid = False
                status_resolved = True
            else:
                time.sleep(2 * current_initial_attempt)
        except Exception as e_generic:
            logger.error(
                f"BRF {brf_id} ({url}) encountered an unexpected error during initial attempt phase: {e_generic}")
            is_valid = False
            status_resolved = True

    time.sleep(random.uniform(0.8, 1.5))
    return brf_id if is_valid else None

# --- Main Function ---
# (The main function remains unchanged from the previous version that included batching)


def main():
    logger.info("Starting Booli.se BRF URL Validator")

    existing_valid_ids = load_json_data(OUTPUT_FILE)
    logger.info(
        f"Loaded {len(existing_valid_ids)} existing valid BRF IDs from {OUTPUT_FILE}")
    existing_valid_ids_set = set(existing_valid_ids)

    while True:
        try:
            start_id_str = input("Enter the starting BRF ID: ")
            if not start_id_str:
                print("Starting ID cannot be empty.")
                continue
            start_id = int(start_id_str)
            if start_id < 0:
                print("Please enter a non-negative starting ID.")
                continue

            num_to_check_str = input(
                f"How many BRF IDs do you want to check (e.g., 400, 800)? Batches of {BATCH_SIZE} will be processed: ")
            if not num_to_check_str:
                print("Number of IDs to check cannot be empty.")
                continue
            num_to_check = int(num_to_check_str)
            if num_to_check <= 0:
                print("Please enter a positive number of IDs to check.")
                continue
            break
        except ValueError:
            print("Invalid input. Please enter numbers only.")

    end_id = start_id + num_to_check
    all_ids_to_check_initially = list(range(start_id, end_id))
    logger.info(
        f"Targeting BRF IDs from {start_id} to {end_id - 1} ({num_to_check} IDs in total)")

    ids_to_process = [
        brf_id for brf_id in all_ids_to_check_initially if brf_id not in existing_valid_ids_set]

    total_ids_to_actually_process = len(ids_to_process)
    logger.info(
        f"Will process {total_ids_to_actually_process} new BRF IDs (after filtering {len(all_ids_to_check_initially) - total_ids_to_actually_process} known valid IDs).")

    if not ids_to_process:
        logger.info("No new IDs to process.")
        return

    newly_found_valid_ids_this_run = []
    overall_processed_count = 0

    try:
        with requests.Session() as session:
            session.headers.update(HEADERS)

            num_batches = (total_ids_to_actually_process +
                           BATCH_SIZE - 1) // BATCH_SIZE
            logger.info(
                f"Preparing to process {total_ids_to_actually_process} IDs in {num_batches} batches of up to {BATCH_SIZE} IDs each.")

            for batch_num_idx in range(num_batches):
                start_index = batch_num_idx * BATCH_SIZE
                end_index = start_index + BATCH_SIZE
                current_batch_ids = ids_to_process[start_index:end_index]

                if not current_batch_ids:
                    logger.info(
                        "No more IDs in current batch slice, ending processing.")
                    break

                logger.info(
                    f"--- Starting Batch {batch_num_idx + 1}/{num_batches} --- ({len(current_batch_ids)} IDs: from {current_batch_ids[0]} to {current_batch_ids[-1]})")

                batch_processed_count_in_current_batch = 0
                batch_start_time = time.time()

                logger.info(
                    f"Using MAX_WORKERS = {MAX_WORKERS} for this batch.")
                with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
                    futures_map = {executor.submit(check_brf_url, session, brf_id): brf_id
                                   for brf_id in current_batch_ids}

                    total_tasks_in_batch = len(futures_map)

                    for future in as_completed(futures_map):
                        original_brf_id = futures_map[future]
                        overall_processed_count += 1
                        batch_processed_count_in_current_batch += 1
                        try:
                            result = future.result()
                            if result is not None:
                                newly_found_valid_ids_this_run.append(result)
                                logger.info(
                                    f"Batch {batch_num_idx + 1} Progress: {batch_processed_count_in_current_batch}/{total_tasks_in_batch} | Overall: {overall_processed_count}/{total_ids_to_actually_process} - Found valid BRF: {result}")

                            if batch_processed_count_in_current_batch % 50 == 0 or batch_processed_count_in_current_batch == total_tasks_in_batch:
                                batch_elapsed_time = time.time() - batch_start_time
                                rate = batch_processed_count_in_current_batch / \
                                    batch_elapsed_time if batch_elapsed_time > 0 else 0
                                logger.info(
                                    f"Batch {batch_num_idx + 1} Status: {batch_processed_count_in_current_batch}/{total_tasks_in_batch} checked ({rate:.2f} IDs/sec). Found {len(newly_found_valid_ids_this_run)} new valid IDs in this run.")

                        except Exception as e:
                            logger.error(
                                f"An error occurred processing future for BRF ID {original_brf_id} in batch {batch_num_idx + 1}: {e}")

                logger.info(
                    f"--- Finished Batch {batch_num_idx + 1}/{num_batches} ---")
                logger.info(
                    f"Found {len(newly_found_valid_ids_this_run)} new valid BRF IDs so far in this run.")

                current_all_valid_ids_to_save = sorted(
                    list(set(existing_valid_ids + newly_found_valid_ids_this_run)))
                save_json_data(current_all_valid_ids_to_save, OUTPUT_FILE)
                logger.info(
                    f"Saved {len(current_all_valid_ids_to_save)} unique valid BRF IDs to {OUTPUT_FILE} after batch {batch_num_idx + 1}.")

                if batch_num_idx < num_batches - 1:
                    logger.info(
                        f"Pausing for {INTER_BATCH_DELAY_SECONDS} seconds before next batch...")
                    time.sleep(INTER_BATCH_DELAY_SECONDS)
                else:
                    logger.info("All batches processed for this run.")

        logger.info(
            f"Finished checking all targeted new IDs ({total_ids_to_actually_process}) or script was interrupted.")
        logger.info(
            f"Found a total of {len(newly_found_valid_ids_this_run)} new valid BRF IDs during this run.")

        final_all_valid_ids = sorted(
            list(set(existing_valid_ids + newly_found_valid_ids_this_run)))
        save_json_data(final_all_valid_ids, OUTPUT_FILE)
        logger.info(
            f"Final save: {len(final_all_valid_ids)} unique valid BRF IDs in {OUTPUT_FILE}")

    except SystemExit as e:
        logger.critical(f"Script halted by SystemExit: {e}")
        logger.info(
            "Progress from completed batches (if any) has been saved. Current batch progress may be lost.")
    except KeyboardInterrupt:
        logger.info("Script interrupted by user (KeyboardInterrupt).")
        logger.info(
            "Saving progress made so far from completed batches and partially completed current batch...")
        final_all_valid_ids_on_interrupt = sorted(
            list(set(existing_valid_ids + newly_found_valid_ids_this_run)))
        save_json_data(final_all_valid_ids_on_interrupt, OUTPUT_FILE)
        logger.info(
            f"Saved {len(final_all_valid_ids_on_interrupt)} unique valid BRF IDs to {OUTPUT_FILE} before exiting.")
    except Exception as e_main:
        logger.error(
            f"An unexpected error occurred in the main execution: {e_main}", exc_info=True)
        logger.info("Attempting to save any progress made so far...")
        final_all_valid_ids_on_error = sorted(
            list(set(existing_valid_ids + newly_found_valid_ids_this_run)))
        save_json_data(final_all_valid_ids_on_error, OUTPUT_FILE)
        logger.info(
            f"Saved {len(final_all_valid_ids_on_error)} unique valid BRF IDs to {OUTPUT_FILE} before exiting due to error.")


if __name__ == "__main__":
    main()
