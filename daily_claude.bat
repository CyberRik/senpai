@echo off
cd E:\my_stuff\OtsukaPhase2
echo Starting daily Claude task...
claude -p "SSH into user@gpu-host. Once connected, perform the daily morning checks and updates. Do not ask for confirmation, just do it and exit."
