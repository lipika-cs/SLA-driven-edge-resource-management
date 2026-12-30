set -e
python3 run_free.py v4/free.csv
python3 run_study_apod.py v4/study_apod.csv 120 window
python3 run_study_apod.py v4/study_apod_w60.csv 60 window
python3 run_study_apod.py v4/study_apod_inc.csv 120 incremental
python3 run_ablation.py v4/ablation.csv
python3 run_adaptive_jump.py window v4/adaptive_jump_win.csv
python3 run_forecast.py v4/forecast.csv
python3 run_capcheck.py v4/capcheck.csv
echo ALLDONE
