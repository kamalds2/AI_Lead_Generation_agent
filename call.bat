@echo off
title AI Voice Outbound Call Initiator
echo ====================================================================
echo   PUSAN IT SERVICES - INITIATING REAL-TIME AI OUTBOUND PHONE CALL
echo ====================================================================
echo Target: +919398872099 (Kamal)
echo Dispatching call via Twilio and Cloudflare Tunnel...
echo.

.\.venv\Scripts\python.exe dial_interactive_call.py

echo.
echo ====================================================================
pause
