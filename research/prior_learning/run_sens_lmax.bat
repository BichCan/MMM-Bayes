@echo off
rem Chay not do nhay L_MAX: 5 lan fit con lai (L14 cua 2d84710b da xong). Chay trong moi truong conda "bayes", thu muc research\prior_learning.
rem Moi lan fit khoang 13-60 phut. Ket qua o outputs\stage1\sens_L14 va sens_L42; ban chinh main_custom khong bi ghi de.
set A=2d84710b67b855c77053d82382d354f8
set B=672c53b9737cabcda47d2e2132db9239
set C=cbfad6a94039777963af80fff33d7502
python stage1_sens_lmax.py %A% --lmax 42 --tag sens_L42 --target-accept 0.99 --draws 1000
python stage1_sens_lmax.py %B% --lmax 14 --tag sens_L14 --target-accept 0.99 --draws 1000
python stage1_sens_lmax.py %B% --lmax 42 --tag sens_L42 --target-accept 0.99 --draws 1000
python stage1_sens_lmax.py %C% --lmax 14 --tag sens_L14 --target-accept 0.99 --draws 1000
python stage1_sens_lmax.py %C% --lmax 42 --tag sens_L42 --target-accept 0.99 --draws 1000
echo XONG
