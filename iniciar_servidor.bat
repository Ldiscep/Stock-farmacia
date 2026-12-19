@echo off
title Farmacia - Servidor
cd /d "%~dp0"
python servidor.py %*
if errorlevel 1 pause
