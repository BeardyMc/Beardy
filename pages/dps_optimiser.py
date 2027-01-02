import streamlit as st
import math
import numpy as np
import pandas as pd
import time
import requests
import json
from pathlib import Path

### seasonal changing bits at the top here for easy editing

FAIRY_FULL_DESC = {
    "Mira": "5% Health gives 6.86% Lifesteal ",
    "Tira": "10% Speed gives 4.45% Ranged Damage",
    "Lora": "10% Lifesteal gives 10% Double Chance",
}

FAIRY_SEASON_SUBTEXT = {
    "Mira": "HP→LS",
    "Tira": "Spd→RDmg",
    "Lora": "LS→DC",
}

def best_substats_Mira(timings, N_ls, melee_q):
    timings=np.array(timings)
    # function for finding optimal substat builds
    cd_max = 0.8
    cc_max = 0.12
    dc_max = 0.2
    dmg_max = 0.15
    if melee_q == "Ranged":
        rdmg_max = 0.15
    else:
        rdmg_max = 0.5
    spd_max = 0.4

    # initialise
    Record=[[0,0,0,0,0,0,0,0]]
    Record_stats=[]

    for i in range(70,101):
        perf=i/100
        bestest=[0,0,0,0,0,24,0]

        for N_cc in range(13):
            CC = min(1, N_cc * cc_max * perf)

            for N_cd in range(13):
                cd = N_cd * cd_max * perf

                for N_dmg in range(13):
                    dmg = N_dmg * dmg_max * perf
                    if melee_q == "Ranged":
                        rdmg_lim = N_dmg
                    else:
                        rdmg_lim = 12
                    for N_rdmg in range(rdmg_lim + 1):  # 0 up to N_dmg inclusive, or 12 if melee
                        rdmg = N_rdmg * rdmg_max * perf

                        for N_dc in range(8):  # 0 to 6 inclusive
                            dc = min(1, dc_max * N_dc * perf)

                            for N_spd in range(1, 13):
                                if (N_cc+N_spd+N_dc+N_rdmg+N_dmg+N_cd) == (24-N_ls):
                                    spd = N_spd * spd_max * perf * 100

                                    B = timings[:,0]<spd
                                    C = timings[B]
                                    time1 = C[-1, 1:3]

                                    APS = (1 - dc) / time1[0] + dc * 2 / time1[1] 
                                    Crit_multi = CC * (1.2 + cd) + 1 - CC
                                    DPS = (dmg + 1) * (rdmg + 1) * Crit_multi * APS

                                    best_new = [N_cc, N_cd, N_dmg, N_rdmg, N_dc, N_spd, DPS]

                                    val_check=6

                                    if DPS > bestest[val_check]:
                                        bestest = best_new
                                        best_val = [perf, CC*100, cd*100, dmg*100, rdmg*100, dc*100, spd, DPS]

                                    elif DPS == bestest[val_check]:
                                        if max(best_new[0:6]) < max(bestest[0:6]):
                                            bestest = best_new
                                            best_val = [perf, CC*100, cd*100, dmg*100, rdmg*100, dc*100, spd, DPS]

        last_row_check = Record[-1][1:6]
        if np.any(last_row_check != bestest[0:5]) and best_val[7]>0:
            new_row = [perf] + bestest
            Record.append(new_row)
            Record_stats.append(best_val) 

    Record = np.array(Record)
    Record = Record[1:] 
    Record_stats = np.array(Record_stats)

    return Record, Record_stats


def best_substats_Tira(timings, N_ls, melee_q):
    timings=np.array(timings)
    # function for finding optimal substat builds
    cd_max = 0.8
    cc_max = 0.12
    dc_max = 0.2
    dmg_max = 0.15
    spd_max = 0.4

    # initialise
    Record=[[0,0,0,0,0,0,0,0]]
    Record_stats=[] 

    for i in range(70,101):
        perf=i/100
        bestest=[0,0,0,0,0,24,0]

        for N_cc in range(13):
            CC = min(1, N_cc * cc_max * perf)

            for N_cd in range(13):
                cd = N_cd * cd_max * perf

                for N_dmg in range(13):  # 0 to 12 inclusive
                    dmg = N_dmg * dmg_max * perf
                    N_rdmg=0
                    for N_dc in range(8):  # 0 to 6 inclusive
                        dc = min(1, dc_max * N_dc * perf)

                        for N_spd in range(1, 13):
                            if (N_cc+N_spd+N_dc+N_dmg+N_cd) == (24-N_ls):
                                    spd = N_spd * spd_max * perf * 100
                                    rdmg = 0.0445 * math.floor(spd/10)
                                    B = timings[:,0]<spd
                                    C = timings[B]
                                    time1 = C[-1, 1:3]

                                    APS = (1 - dc) / time1[0] + dc * 2 / time1[1]
                                    Crit_multi = CC * (1.2 + cd) + 1 - CC

                                    DPS = (dmg + 1) * (rdmg + 1) * Crit_multi * APS




                                    best_new = [N_cc, N_cd, N_dmg, N_rdmg, N_dc, N_spd, DPS]

                                    val_check=6
                                    if DPS > bestest[val_check]:
                                        bestest = best_new
                                        best_val = [perf, CC*100, cd*100, dmg*100, rdmg*100, dc*100, spd, DPS]

                                    elif DPS == bestest[val_check]:
                                        if max(best_new[0:6]) < max(bestest[0:6]):
                                            bestest = best_new
                                            best_val = [perf, CC*100, cd*100, dmg*100, rdmg*100, dc*100, spd, DPS]

        last_row_check = Record[-1][1:6]
        if np.any(last_row_check != bestest[0:5]) and best_val[7]>0:
            new_row = [perf] + bestest
            Record.append(new_row)
            Record_stats.append(best_val)

    Record = np.array(Record)
    Record = Record[1:]
    Record_stats = np.array(Record_stats) 

    return Record, Record_stats


def best_substats_Lora(timings, N_ls, melee_q):
    timings=np.array(timings)
    # function for finding optimal substat builds
    cd_max = 0.8
    cc_max = 0.12
    dc_max = 0.2
    dmg_max = 0.15
    if melee_q == "Ranged":
        rdmg_max = 0.15
    else:
        rdmg_max = 0.5
    spd_max = 0.4


    # initialise
    Record=[[0,0,0,0,0,0,0,0]]
    Record_stats=[] 

    for i in range(70,101):
        perf=i/100
        bestest=[0,0,0,0,0,24,0]

        for N_cc in range(13):
            CC = min(1, N_cc * cc_max * perf)

            for N_cd in range(13):
                cd = N_cd * cd_max * perf

                for N_dmg in range(13):  # 0 to 6 inclusive
                    dmg = N_dmg * dmg_max * perf
                    if melee_q == "Ranged":
                        rdmg_lim = N_dmg
                    else:
                        rdmg_lim = 12
                    for N_rdmg in range(rdmg_lim + 1):  # 0 up to N_dmg inclusive
                        rdmg = N_rdmg * rdmg_max * perf

                        for N_dc in range(2,8):  # 0 to 7 inclusive
                            dc = min(1.0, 0.1 * math.floor((dc_max * N_dc * perf + 1e-12) / 0.1))

                            for N_spd in range(1, 13):
                                if (N_cc+N_spd+N_dc+N_rdmg+N_dmg+N_cd) == (24-N_ls):
                                    spd = N_spd * spd_max * perf * 100

                                    B = timings[:,0]<spd
                                    C = timings[B]
                                    time1 = C[-1, 1:3]

                                    APS = (1 - dc) / time1[0] + dc * 2 / time1[1]
                                    Crit_multi = CC * (1.2 + cd) + 1 - CC

                                    DPS = (dmg + 1) * (rdmg + 1) * Crit_multi * APS


                                    best_new = [N_cc, N_cd, N_dmg, N_rdmg, N_dc, N_spd, DPS]

                                    val_check=6

                                    if DPS > bestest[val_check]:
                                        bestest = best_new
                                        best_val = [perf, CC*100, cd*100, dmg*100, rdmg*100, dc*100, spd, DPS]

                                    elif DPS == bestest[val_check]:
                                        if max(best_new[0:6]) < max(bestest[0:6]):
                                            bestest = best_new
                                            best_val = [perf, CC*100, cd*100, dmg*100, rdmg*100, dc*100, spd, DPS]

        last_row_check = Record[-1][1:6]
        if np.any(last_row_check != bestest[0:5]) and best_val[7]>0:
            new_row = [perf] + bestest
            Record.append(new_row)
            Record_stats.append(best_val)

    Record = np.array(Record)
    Record = Record[1:]
    Record_stats = np.array(Record_stats)

    return Record, Record_stats



### seasonal functions over

st.title("Beardy's Forge Master DPS Optimiser")



