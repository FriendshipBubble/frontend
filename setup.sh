#!/bin/bash

# Create the Flask admin panel project structure
echo "Setting up ChatBot Admin Panel..."

# Create directories if they don't exist
mkdir -p templates/auth
mkdir -p templates/dashboard
mkdir -p templates/settings
mkdir -p services
mkdir -p routes
mkdir -p static/css
mkdir -p static/js

# Install Python dependencies
echo "Installing dependencies..."
pip install -r requirements.txt

# Create .env file if it doesn't exist
if [ ! -f .env ]; then
    cp .env.example .env
    echo "Created .env file. Please update it with your configuration."
fi

echo "Setup complete!"
echo ""
echo "Next steps:"
echo "1. Update .env with your Discord OAuth credentials"
echo "2. Set API_BASE_URL and SERVICE_API_KEY to connect to Mira"
echo "3. Run: python app.py"
echo "4. Visit: http://localhost:5000"
