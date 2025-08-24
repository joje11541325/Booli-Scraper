#!/usr/bin/env python3
"""
Setup script for Booli Scraper Client
This script helps set up the environment for the Booli scraper.
"""

import subprocess
import sys
import os
import platform

def run_command(command, description):
    """Run a command and handle errors."""
    print(f"🔄 {description}...")
    try:
        result = subprocess.run(command, shell=True, check=True, capture_output=True, text=True)
        print(f"✅ {description} completed successfully")
        return True
    except subprocess.CalledProcessError as e:
        print(f"❌ {description} failed:")
        print(f"   Error: {e.stderr}")
        return False

def check_python_version():
    """Check if Python version is compatible."""
    version = sys.version_info
    if version.major < 3 or (version.major == 3 and version.minor < 7):
        print("❌ Python 3.7 or higher is required")
        print(f"   Current version: {version.major}.{version.minor}.{version.micro}")
        return False
    print(f"✅ Python version {version.major}.{version.minor}.{version.micro} is compatible")
    return True

def setup_virtual_environment():
    """Set up a virtual environment."""
    if os.path.exists("venv"):
        print("ℹ️  Virtual environment 'venv' already exists")
        return True
    
    print("🔄 Creating virtual environment...")
    if run_command("python -m venv venv", "Creating virtual environment"):
        print("✅ Virtual environment created successfully")
        return True
    return False

def install_dependencies():
    """Install required dependencies."""
    # Determine activation command based on OS
    if platform.system() == "Windows":
        activate_cmd = "venv\\Scripts\\activate"
        pip_cmd = "venv\\Scripts\\pip"
    else:
        activate_cmd = "source venv/bin/activate"
        pip_cmd = "venv/bin/pip"
    
    print("🔄 Installing dependencies...")
    if run_command(f"{pip_cmd} install -r requirements.txt", "Installing dependencies"):
        print("✅ Dependencies installed successfully")
        return True
    return False

def create_credentials_template():
    """Create a template for credentials file."""
    if os.path.exists("booli_credentials.json"):
        print("ℹ️  Credentials file already exists")
        return True
    
    template = '''{
    "username": "your_email@example.com",
    "password": "your_password"
}'''
    
    try:
        with open("booli_credentials_template.json", "w") as f:
            f.write(template)
        print("✅ Created credentials template file")
        print("   📝 Edit 'booli_credentials_template.json' with your Booli.se credentials")
        print("   📝 Rename it to 'booli_credentials.json' when ready")
        return True
    except Exception as e:
        print(f"❌ Failed to create credentials template: {e}")
        return False

def main():
    """Main setup function."""
    print("🚀 Booli Scraper Setup")
    print("=" * 40)
    
    # Check Python version
    if not check_python_version():
        return False
    
    # Set up virtual environment
    if not setup_virtual_environment():
        return False
    
    # Install dependencies
    if not install_dependencies():
        return False
    
    # Create credentials template
    if not create_credentials_template():
        return False
    
    print("\n🎉 Setup completed successfully!")
    print("\n📋 Next steps:")
    print("1. Edit 'booli_credentials_template.json' with your Booli.se credentials")
    print("2. Rename it to 'booli_credentials.json'")
    print("3. Activate the virtual environment:")
    if platform.system() == "Windows":
        print("   venv\\Scripts\\activate")
    else:
        print("   source venv/bin/activate")
    print("4. Run the scraper: python booli_scraper.py")
    
    return True

if __name__ == "__main__":
    success = main()
    if not success:
        print("\n❌ Setup failed. Please check the errors above.")
        sys.exit(1)
