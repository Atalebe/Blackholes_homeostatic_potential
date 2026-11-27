@echo off
setlocal
set "BH_REPO=/home/satal/bh_stability_vector_space"
set "BH_RUN_LABEL=windows_review_%RANDOM%_%RANDOM%"
wsl.exe -d Ubuntu-24.04 -e bash "%BH_REPO%/continuation/simba_release_adoption_002/run_bundle_no_exit.sh" --mode verify --repo-root "%BH_REPO%" --output "%BH_REPO%/outputs/protocol/simba_release_adoption_002/%BH_RUN_LABEL%"
set "BH_RESULT=%ERRORLEVEL%"
echo.
echo Black-hole bundle finished with status %BH_RESULT%.
pause
exit /b %BH_RESULT%
