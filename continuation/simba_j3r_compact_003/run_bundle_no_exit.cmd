@echo off
setlocal
set "BH_J3R_REPO=/home/satal/bh_stability_vector_space"
set "BH_J3R_LABEL=windows_review_%RANDOM%_%RANDOM%"
wsl.exe -d Ubuntu-24.04 -e bash "%BH_J3R_REPO%/continuation/simba_j3r_compact_003/run_bundle_no_exit.sh" --mode qualify --repo-root "%BH_J3R_REPO%" --output "/home/satal/bh_j3r_work/003/%BH_J3R_LABEL%"
set "BH_J3R_RESULT=%ERRORLEVEL%"
echo.
echo J3R verification finished with status %BH_J3R_RESULT%.
pause
exit /b %BH_J3R_RESULT%
