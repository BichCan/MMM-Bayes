@echo off
rem Do nhay khoang cach nut xu huong (60, 240) va bac Fourier nam (2, 5) tren 3 cong ty. Chay trong moi truong conda "bayes", thu muc research\prior_learning.
rem Ban chinh (120 ngay, nam 3, tuan 2) da co o outputs\stage1\main_custom, khong chay lai. Moi lan fit khoang 13-60 phut, tong 12 lan.
set A=2d84710b67b855c77053d82382d354f8
set B=672c53b9737cabcda47d2e2132db9239
set C=cbfad6a94039777963af80fff33d7502
for %%I in (%A% %B% %C%) do (
  python stage1_sens_trend_fourier.py %%I --node-gap 60 --tag sens_node60 --target-accept 0.99 --draws 1000
  python stage1_sens_trend_fourier.py %%I --node-gap 240 --tag sens_node240 --target-accept 0.99 --draws 1000
  python stage1_sens_trend_fourier.py %%I --k-year 2 --tag sens_ky2 --target-accept 0.99 --draws 1000
  python stage1_sens_trend_fourier.py %%I --k-year 5 --tag sens_ky5 --target-accept 0.99 --draws 1000
)
echo XONG
