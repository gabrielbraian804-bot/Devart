@echo off

sfc/scannow
dism online /cleanup-image /restorehealth
chkdsk /f
ipconfg flushdns

del /q/f/s %temp%*
del/q/f/s temp*

echo revisão!!!
pause