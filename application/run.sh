#!/bin/bash

# Activate virtual environment if it exists, otherwise create it
if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
fi

echo "Activating virtual environment..."
source venv/bin/activate

echo "Installing dependencies..."
pip install -q -r requirements.txt

echo "Starting Flask application..."
echo "Application will be available at http://localhost:5002"
echo "Press Ctrl+C to stop the server"
echo ""

python app.py

