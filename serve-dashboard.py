# Simple HTTP Server for Dashboard
# This serves the dashboard.html file to avoid CORS issues

import http.server
import socketserver
import webbrowser
import os

PORT = 5500
DIRECTORY = os.path.dirname(os.path.abspath(__file__))

class MyHTTPRequestHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DIRECTORY, **kwargs)

print(f"Starting HTTP Server on port {PORT}...")
print(f"Serving files from: {DIRECTORY}")
print(f"\nDashboard URL: http://localhost:{PORT}/dashboard.html")
print("\nPress Ctrl+C to stop the server\n")

with socketserver.TCPServer(("", PORT), MyHTTPRequestHandler) as httpd:
    # Open browser automatically
    webbrowser.open(f'http://localhost:{PORT}/dashboard.html')
    httpd.serve_forever()
