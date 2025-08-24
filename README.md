# Booli Scraper - Energideklaration PDF Downloader

A Python-based web scraper for downloading Energideklaration PDF files from Booli.se for Bostadsrättsföreningar (BRF).

## Features

- **Automated PDF Downloads**: Downloads Energideklaration PDFs from Booli.se
- **Session Management**: Handles login and maintains session cookies
- **Progress Tracking**: Tracks successful and failed downloads
- **Resume Capability**: Can resume from where it left off
- **File Management**: Automatically names files with BRF ID and name
- **Error Recovery**: Handles network issues and login timeouts

## Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Set Up Credentials

Create a `booli_credentials.json` file with your Booli.se login:

```json
{
    "username": "your_email@example.com",
    "password": "your_password"
}
```

**Note**: This file is excluded from git for security. You'll need to create it manually.

### 3. Run the Scraper

```bash
python booli_scraper.py
```

## Usage Guide

### Main Menu Options

1. **Process BRFs from 'valid_urls.json' file** - Download from a predefined list
2. **Process BRFs from 'valid_urls.json' starting from a specific BRF ID** - Resume from a specific ID
3. **Process BRFs from 'valid_urls.json' with starting index and amount** - Process a specific range
4. **Process BRFs from 'failed_downloads.json'** - Retry failed downloads
5. **Specify a range manually** - Enter custom BRF ID range
6. **Test download with a known BRF ID** - Test the scraper with a working ID
7. **Show status of all tracking files** - View current progress
8. **Clean up tracking files** - Fix inconsistencies between tracking and actual files
9. **Exit** - Close the scraper

### Recommended Workflow

1. **First Run**: Use option 6 to test with a known BRF ID
2. **Start Downloading**: Use option 2 to process from the last succesful download in valid_urls.json
3. **Retry Failed**: Use option 4 to retry failed downloads after a couple 1000 pdfs
3. **Monitor Progress**: Use option 7 to check status
4. **Handle Issues**: Use option 8 to clean up if needed, removing doubles etc.


## File Structure

```
BOOLI_SCRAPER/
├── booli_scraper.py          # Main scraper script
├── url_validator.py          # URL validation script
├── requirements.txt          # Python dependencies
├── README.md                 # This file
├── .gitignore               # Git ignore rules
├── booli_credentials.json   # Your login credentials (create this)
├── energideklarationer/     # Downloaded PDF files
├── successful_downloads.json # Tracking: successful downloads
├── failed_downloads.json    # Tracking: failed downloads
├── failed_retrys.json       # Tracking: failed retry attempts
└── valid_urls.json          # List of valid BRF URLs to process
```

## Configuration

### Chrome Browser Setup

The scraper uses Chrome with Selenium. It will automatically:
- Download ChromeDriver if needed
- Configure download directory to `energideklarationer/`
- Set up browser preferences for PDF downloads

### Download Settings

- **Download Directory**: `energideklarationer/`
- **File Naming**: `{BRF_ID}-{BRF_NAME}.pdf`
- **Timeout**: 30 seconds per download
- **Delay**: 1-3 seconds between downloads

## Troubleshooting

### Common Issues

1. **Login Failed**
   - Check your credentials in `booli_credentials.json`
   - Ensure your Booli.se account is active
   - Try running option 6 to test login

2. **Downloads Not Working**
   - Check internet connection
   - Verify Booli.se is accessible
   - Try option 4 to retry files

3. **Missing Files**
   - Use option 8 to clean up tracking inconsistencies
   - Check the `energideklarationer/` directory for actual files
   - Use option 4 to retry failed downloads

4. **Browser Issues**
   - Ensure Chrome is installed
   - Check if ChromeDriver is compatible with your Chrome version
   - Try updating Chrome to the latest version

### Error Messages

- **"No download link found"**: BRF doesn't have an Energideklaration available
- **"Login form detected"**: Session expired, will auto-relogin
- **"PDF download timed out"**: Network issue or large file, will retry
- **"Could not rename file"**: File system issue, but download may have succeeded

## Progress Tracking

The scraper maintains three tracking files:

- **`successful_downloads.json`**: BRF IDs that were successfully downloaded
- **`failed_downloads.json`**: BRF IDs that failed (can be retried)
- **`failed_retrys.json`**: BRF IDs that failed retry attempts

### Checking Progress

Use option 7 to see a comprehensive status report including:
- Number of successful downloads
- Number of failed downloads
- Number of failed retries
- Duplicate detection
- Sample IDs from each category

## Performance

- **Speed**: Most downloads complete in 3-8 seconds
- **Reliability**: Improved file handling prevents wrong content assignments
- **Resume**: Can stop and resume at any time
- **Batch Processing**: Can process hundreds of BRFs in one session

## Security Notes

- **Credentials**: Never commit `booli_credentials.json` to version control
- **Cookies**: Session cookies are stored locally in `booli_cookies.pkl`
- **Rate Limiting**: Built-in delays prevent overwhelming the server

## Support

If you encounter issues:

1. Check the log file `booli_advanced_scraper.log` for detailed error messages
2. Use option 7 to check the current status
3. Try option 8 to clean up any tracking inconsistencies
4. Use option 6 to test with a known working BRF ID

## Recent Improvements

- **Better File Handling**: Improved download detection and file renaming
- **Cleanup Tools**: Option 8 to fix tracking file inconsistencies
- **Progress Monitoring**: Enhanced status reporting
- **Error Recovery**: Better handling of network issues and timeouts
