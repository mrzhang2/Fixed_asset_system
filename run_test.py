"""Debug script to run Flask app and capture errors"""
import sys
sys.stdout.reconfigure(encoding='utf-8')

from app import app

if __name__ == '__main__':
    print("Starting app on port 5001...")
    app.run(host='127.0.0.1', port=5001, debug=False, use_reloader=False, threaded=True)
