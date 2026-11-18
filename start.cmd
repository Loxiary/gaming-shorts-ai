@echo off
rem Lanceur double-cliquable : contourne la politique d'execution PowerShell
rem (Restricted par defaut sur un Windows neuf) et garde la fenetre ouverte.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start.ps1" -Open %*
echo.
pause
