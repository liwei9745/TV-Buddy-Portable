#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fm_epg_standalone.py — 央广 radio.cn 广播节目单 -> XMLTV (单文件版)

374 台有节目单的电台已内置在脚本里 (CHANNELS 表: 台号/台名/台标),
不需要 group_radio.json 等频道表文件, 拷一个 py 到哪都能跑.
其余与 fm_epg.py 相同: 官方接口免登入免签名, 一次 POST 拉一台
指定日期段的节目单; 默认只抓今天和明天, 8 路并发.

官方源: POST https://ytapi.radio.cn/ytsrv/srv/interactive/program/list
  参数 startdate/enddate/broadCastId, 头 equipmentsource: WEB

频道: tvg-id = fm-<broadCastId> (如 fm-641 音乐之声);
      display-name 用官方台名; icon 为台标 (无台标的台不写).

用法:
  python3 fm_epg_standalone.py            # 374 台, 今天和明天 2 天
  python3 fm_epg_standalone.py --back 1 --days 8   # 昨天起 8 天
  python3 fm_epg_standalone.py --only 641,640      # 只抓指定台
  python3 fm_epg_standalone.py --serve 19547       # HTTP 服务 (/fm_epg.xml)

输出: fm_epg.xml (与脚本同目录); 状态: fm_epg.state.json (同目录)
时区: Asia/Shanghai (+0800); 依赖: Python 3 标准库.
注意: 默认 8 路并发 (--workers 可调), 每路间隔 0.5~1.5 秒;
      state 存全量节目 (断点续跑, 窗口日期不变时已抓的台直接复用);
      失败台下轮照常重抓; 抓到但节目数为 0 的台记入 state 的
      excluded 并从输出排除, --only 点名时才复查.
"""

import argparse
import datetime as dt
import json
import os
import random
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

CST = dt.timezone(dt.timedelta(hours=8))
API = "https://ytapi.radio.cn/ytsrv/srv/interactive/program/list"
HEADERS = {
    "equipmentsource": "WEB",
    "Content-Type": "application/x-www-form-urlencoded",
}
TIMEOUT = 20
MAX_RETRY = 3
RETRY_BACKOFF = 3
SLEEP_MIN = 0.5
SLEEP_MAX = 1.5
LONG_BREAK_EVERY = 50
LONG_BREAK_MIN = 3.0
LONG_BREAK_MAX = 8.0
# 内置频道表: 374 台有节目单的电台 (台号, 台名, 台标), 2026-12-15 定版
# 来源: 云听全量扫描后筛出的有 EPG 台; 新增台需在表尾按格式加一行
CHANNELS = [
    ('353', '北京新闻广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F21%2Fz8fv10BRlL6nFF1xzGKYemBpJQq49thcp9n4Z2024072321746.jpg'),
    ('354', '北京交通广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F21%2FDp3MezEeI6Za8n5AbyUx6N9hO2024072321247.jpg'),
    ('355', '北京文艺广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F21%2FuM7n3l5i0aiYvEiCTiiYwATJcm4IB9lKCvqyEIWUo2024072321782.jpg'),
    ('356', '北京音乐广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F21%2FfygC6YqMP017tXt2nQk2024072321996.png'),
    ('357', '北京城市广播副中心之声', 'https://ytmedia.radio.cn/25010/adfile/202607/28/00/JCTUgBxvCfxNM4ZtlD3SZOnPj69P2026072800788.jpg'),
    ('359', '北京体育广播', 'https://ytmedia.radio.cn/25010/adfile/202607/27/23/b2026072723341.jpg'),
    ('370', '第一财经广播', 'https://ytmedia.radio.cn/25010/adfile/202601/13/14/gF2026011314536.jpg'),
    ('372', '重庆音乐广播', 'https://ytmedia.radio.cn/25010/adfile/202609/09/16/ykeI47wdx1iIFshmG9FJGtXdQt2026090916307.png'),
    ('376', '重庆私家车广播', 'https://ytmedia.radio.cn/CCYT%2F202401%2F19%2F11%2Fy8EjdcZM2024011911818.jpg'),
    ('378', '河北综合广播', 'http://ytdem.radio.cn/oldres/cnvod/audio2017/ondemand/media/1100/20210824/1629794765975.jpg'),
    ('379', '河北经济广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F24%2F22%2FAmeRyE4GNIbVh0MjM1Bpsmi2KOzP1n8aa5i2024072422708.jpg'),
    ('380', '河北交通广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F24%2F22%2F82ZrwWWqi8D1Rm15nSeeVfDhXiekE1KR1hCTotp0202407242245.jpg'),
    ('381', '河北音乐广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F24%2F22%2F8ER1vrn4PFQm9SK6Y2024072422239.jpg'),
    ('383', '河北文艺广播', 'http://ytdem.radio.cn/oldres/cnvod/audio2017/ondemand/img/1100/20191217/1576568674361.jpg'),
    ('385', '保定新闻广播', 'http://iovimg.radio.cn/mz/images/202110/f66bd1c3-c368-4e23-91f1-a9ed47a01bfe/default.png'),
    ('390', '衡水交通广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F05%2F18%2FeNqomOwoDEpWau9FhGYt1txgsF5wEIBetjX4fdevY8GC3MEUS2024120518201.png'),
    ('391', '河南新闻广播', 'http://ytmedia.radio.cn/radioLogo/10595236.png'),
    ('392', '河南经济广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F24%2F22%2F2hIRoUy2024072422864.jpg'),
    ('393', '河南交通广播', 'http://ytmedia.radio.cn/radioLogo/10594944.png'),
    ('395', '魅力881河南音乐广播', 'https://ytmedia.radio.cn/CCYT%2F202408%2F27%2F18%2FLAkgX75JQgYsKYnqaPGIzFnYdq5uKpUjYOMSS0dfGa1h2024082718421.png'),
    ('397', '河南旅游广播·私家车999', 'https://ytmedia.radio.cn/CCYT%2F202212%2F20%2F11%2F5eKoezUq64VSPPCTfimjegSgWJjEgvfpoVltfgo6V2022122011820.png'),
    ('412', '江苏新闻综合广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F03%2F22%2FBDPEExTRMXxlABWCrzqspOJbIEM7ahTBC5TA202409032262.png'),
    ('414', '江苏经典流行音乐', 'https://ytmedia.radio.cn/CCYT%2F202409%2F03%2F22%2F3t1R2F9BBXcyh4CuLtaF2024090322427.png'),
    ('415', '江苏音乐广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F03%2F22%2FHFWwDfSwjvCHA8Ni6wjQtnIfOhbmFfMIjYxzbZ8sEn2024090322879.png'),
    ('417', '江苏金陵之声', 'https://ytmedia.radio.cn/CCYT%2F202409%2F03%2F22%2FFCkH7oQT4rOrsMUGsFOus2PTHbzIITQB2024090322453.png'),
    ('418', '江苏交通广播', 'http://ytdem.radio.cn/oldres/cnvod/audio2017/ondemand/media/1100/20170703/1499072377079.jpg'),
    ('419', '江苏财经广播', 'https://ytmedia.radio.cn/25010/adfile/202609/09/16/Cx68LZYHTng2026090916707.png'),
    ('420', '江苏健康广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F03%2F22%2FBk2rfp1FqXHZsK63LN5LR2024090322757.jpg'),
    ('421', '江苏故事广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F03%2F22%2FhREpN9RyqWH2024090322617.png'),
    ('432', '靖江广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F31%2F15%2FtI9tE93ldBz3kBkEQy6ABtsTk8lXOf3P2nVqauMQF2024073115353.jpg'),
    ('433', '贵州经济广播', 'https://ytmedia.radio.cn/CCYT%2F202206%2F17%2F15%2F6IFShhHstXPq8MLBLWCFN4hltf99PsFt202206171545.jpg'),
    ('435', '贵州音乐广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F24%2F21%2FSNngAB6vzeRq3kjQOOfDWMKOBFuNQRsZjW2024072421749.jpg'),
    ('436', '贵州旅游广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F24%2F22%2FdzExV26SGpwXin8b1tX39HlCZ6Sfrm2024072422954.png'),
    ('438', '贵州综合广播', 'http://ytdem.radio.cn/oldres/cnvod/audio2017/ondemand/img/1100/20191217/1576569520301.png'),
    ('445', '四川经济广播', 'https://ytmedia.radio.cn/CCYT%2F202208%2F31%2F13%2FlFu0pt3wLS6E8NdKzIRVe3WRgKxNdgLbDgfLtQNhWbbYTeF2022083113837.png'),
    ('446', '四川文艺广播', 'https://ytmedia.radio.cn/CCYT%2F202208%2F31%2F16%2FGpEzsPwZqi5LAQHb7MK9lTx2022083116715.png'),
    ('447', '四川岷江音乐频率', 'https://ytmedia.radio.cn/CCYT%2F202412%2F09%2F10%2F3e1MiMy9neX2024120910164.png'),
    ('448', '四川新闻广播', 'https://ytmedia.radio.cn/CCYT%2F202208%2F31%2F16%2Fkqf6XkQwfRDrIg2022083116106.jpg'),
    ('449', '四川交通广播', 'https://ytmedia.radio.cn/CCYT%2F202208%2F31%2F17%2F0Xhe5G5H6OME3db8TKENRObpZeW3TsOSmn1r202208311732.png'),
    ('450', '四川城市之音', 'https://ytmedia.radio.cn/CCYT%2F202208%2F31%2F17%2Fn6kFI4Pwl1xsvkaAAV2022083117129.png'),
    ('451', '四川民族广播', 'https://ytmedia.radio.cn/CCYT%2F202208%2F31%2F14%2FwPYR5j8rzsEG5k1P5tLFN02rCEFb05JEAS2022083114621.png'),
    ('452', '四川综合广播', 'https://ytmedia.radio.cn/CCYT%2F202208%2F31%2F16%2FokdWxGdGRmEd9wEiamK8sPhFsArPR2Hj9aPmZgnqtadvaP862022083116475.jpg'),
    ('453', '天府之声', 'https://ytmedia.radio.cn/CCYT%2F202409%2F03%2F22%2FjuKah7gIY7iCz3yfx7CPckB2024090322846.png'),
    ('470', '福建新闻广播', 'http://ytdem.radio.cn/oldres/cnvod/audio2017/ondemand/media/1100/20170614/1497426277879.jpg'),
    ('471', '福建音乐广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F21%2FRTCuR5UFeQUSZhcCJPQePVvp75dxH762024072321813.png'),
    ('472', '福建987私家车广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F21%2FVcGtyoFK1Fi482024072321134.jpg'),
    ('473', '福建交通应急广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F21%2FFLMxN6dUH6PVxeSqg2024072321619.jpg'),
    ('474', '福建经济电台961', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F21%2F7zLcPBmJog0VPU9NTEAoTLtdhFv6htI7BpeRSO2024072321152.png'),
    ('480', '福建东南广播', 'http://ytdem.radio.cn/oldres/cnvod/audio2017/ondemand/img/1100/20191217/1576569899629.png'),
    ('487', '广东新闻广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F22%2FX76HSvygvzYwapDJ2uhLlZV5MmNFqfrYdK6ST8Bu2024072322258.png'),
    ('488', '广东股市广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F22%2FjRVqBacHWAqC4DJt202407232208.png'),
    ('489', '广东音乐之声', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F22%2FP1KNLcMa9uRtZgTYYElThRw7lScvEGJpOGIfgnMmviHi2024072322825.png'),
    ('490', '广东文体广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F22%2FVA3MvQFN5OLVCVeauxwB9TzXIJXhrpKq4ZjEzVVRk2024072322232.png'),
    ('491', '广东城市之声', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F22%2FwdsgSl2024072322504.png'),
    ('492', '广东珠江之声', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F22%2FtqSF0zXfVkShI0W8z6attCC8pNdKUuiDTmd2cjC4Ua3Bh6q2024072322138.png'),
    ('493', '广东珠江经济台', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F22%2F712024072322688.png'),
    ('494', '广东南方生活广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F22%2Fbb3zgK2dTCzktSkc7RSKfF3L4U6emeCFd0ObcmXqINfL2024072322723.png'),
    ('495', '广东交通之声', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F22%2FzNSBhJU707JcNmCD9MO2024072322980.png'),
    ('497', '深圳交通频率-快乐1062', 'https://ytmedia.radio.cn/CCYT%2F202212%2F12%2F15%2FtBHvvULz5V4Nalz9Sz202212121556.png'),
    ('498', '深圳音乐频率-飞扬971', 'https://ytmedia.radio.cn/CCYT%2F202212%2F12%2F15%2FUZFLvr202212121520.png'),
    ('499', '深圳生活频率-生活942', 'https://ytmedia.radio.cn/CCYT%2F202212%2F12%2F15%2FJuZ6LNgCWsK8BOycngcT7uhaa22022121215343.png'),
    ('508', '江西交通广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F20%2FnAhNNCZh4ccq2MA6PVl6hceXk6ayHaH1902024091020811.jpg'),
    ('516', '山东交通广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F21%2FXrszhYExMuq0YAGCrhFSeRfXR0ZB3Scorux1oHW2024091021693.jpg'),
    ('520', '山东体育休闲广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F21%2FuNd3iTBKmLj72024091021147.jpg'),
    ('522', '山东乡村广播', 'http://ytdem.radio.cn/oldres/cnvod/audio2017/ondemand/media/1100/20220519/1652949003477.jpg'),
    ('541', '海南新闻广播', 'https://ytmedia.radio.cn/CCYT%2F202301%2F11%2F12%2FrwTMnXUCD30E202301111290.png'),
    ('542', '海南交通广播', 'https://ytmedia.radio.cn/CCYT%2F202206%2F10%2F16%2FdqxJ2022061016307.png'),
    ('543', '海南音乐广播', 'https://ytmedia.radio.cn/CCYT%2F202206%2F10%2F16%2FSdzjgth2jViaS026Ri6UFhaqNf3dy9xw0TN2022061016624.png'),
    ('544', '吉林新闻综合广播', 'https://ytmedia.radio.cn/CCYT%2F202408%2F23%2F21%2FYxEUATG2ABbvnjgZzo5OYIP42024082321417.png'),
    ('545', '吉林经济广播', 'https://ytmedia.radio.cn/CCYT%2F202408%2F23%2F21%2F8F20e5jAfoBv76U7oOs0AFDiVRMx9202408232177.png'),
    ('546', '吉林交通广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F30%2F22%2F2024073022913.jpg'),
    ('547', '吉林乡村广播', 'https://ytmedia.radio.cn/CCYT%2F202408%2F23%2F21%2FFa5diaW3aevBWQ1zXjWAEiPCA2024082321847.png'),
    ('559', '陕西新闻广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F18%2Fm0fCIEHT0y9JfGFlfqTFa82TrlH3vhq9K5VDPa6tXO5se202409101849.png'),
    ('560', '唐诗电台', 'https://ytmedia.radio.cn/25010/adfile/202609/25/10/TH8aZbgugtYG135PnvDD6BPWUXPM18XJaVNQuXxj2026092510896.jpg'),
    ('561', '陕西音乐广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F18%2FVyuznLakW5tm6rmVK2024091018611.jpg'),
    ('562', '陕西戏曲广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F18%2FWCrscLQ7TTfqFv9y7D7DPrX202409101828.jpg'),
    ('563', '陕西交通广播', 'https://ytmedia.radio.cn/25010/adfile/202609/25/10/Tdku2mqiHRu2QJUdg2026092510749.jpg'),
    ('564', '陕西农村广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F18%2FEgS0O1SParsuPYIw12024091018422.jpg'),
    ('565', '陕西青少广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F18%2FAr0eHll0DkZaZujGtVY3CKyQUL9202409101873.jpg'),
    ('566', '陕西都市广播（陕广新闻）', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F18%2FFvqmhbQrfHPksBn7dhcFazHkGRMZ2ztC6DmH0UWLhJNYl8hI2024091018632.jpg'),
    ('571', '内蒙古交通之声', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F22%2FmXTcxXRTRhG6UQwxovLamYqyziO2024091022709.jpg'),
    ('572', '内蒙古音乐之声', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F22%2FOzG3nBc7gcTOa2024091022928.jpg'),
    ('573', '内蒙古评书曲艺广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F22%2F809VYecZJ2024091022280.jpg'),
    ('574', '内蒙古农村牧区广播（绿野之声）', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F21%2Fl5yATfSweuIsgbXKFmPwUPk1pZKqGOELTFDe2p9iOrh2024091021144.jpg'),
    ('575', '内蒙古蒙古语广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F21%2Fb0zCMm5YxyFWiYx2024091021410.jpg'),
    ('576', '内蒙古汉语新闻综合广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F21%2FeGQ5Kp2hT2imerbicmp30rVYZSr2rCCTVnydpmHefkdxSeYBb2024091021268.jpg'),
    ('577', '内蒙古经济生活广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F22%2FOQPJmlagoBWl0WiGeWuFR3UZZQG5FabVKStDl9g0hn1mgSAVC2024091022829.jpg'),
    ('585', '广西交通广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F22%2FY4yBrwcik3nhqz584TcNXix1ufR2f0rjal0kYu9pO2024072322279.jpg'),
    ('586', '广西私家车广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F22%2FIfENQEMCTodYQHS2024072322223.jpg'),
    ('587', '广西经济广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F22%2Fr0jNxzAk8sr9YoCHuM2dnveVuvdSrAS7ARuOQNM0Bhd2024072322202.jpg'),
    ('590', '广西音乐台', 'https://ytmedia.radio.cn/CCYT%2F202404%2F30%2F16%2FgNxxXE3I9tdYTxI3UOqfUhhZeehWJ9oZzAqG5vzGIzH2024043016278.jpg'),
    ('591', '云南新闻广播', 'https://ytmedia.radio.cn/CCYT%2F202212%2F23%2F16%2FeX5cXcYi4SHftQV655WQ2022122316358.png'),
    ('592', '云南音乐广播', 'https://ytmedia.radio.cn/CCYT%2F202212%2F23%2F16%2FjR7IAkelA4oiZbnLTEv03zbiFrG8PJhYkG9tu202212231606.png'),
    ('596', '云南民族广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F23%2Fr7aTHeZbOlXDJkNkBZD6RE5htmvjkxgN2024091023666.jpg'),
    ('599', '安徽综合广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F20%2F7UD3U0bncsbHFPya0MF2024072320388.jpg'),
    ('600', '安徽经济广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F20%2FySDxekAkYODX0CiElAjIfhrzA5Af0ugnlKkGHhTboa2024072320988.jpg'),
    ('601', '安徽音乐广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F21%2FqrAYKFsw1eT1zBqivRaAw7wqDTub9JBBRe2024072321762.PNG'),
    ('602', '安徽生活广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F20%2FJwbi4NDQ2024072320225.png'),
    ('603', '安徽交通广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F20%2FPIaFilaog3C7OCpvyjBJ1soT40EMErj1y2024072320478.jpg'),
    ('604', '安徽农村广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F20%2Fe3Tt7oCvlk7Jqvc9quZuStEXorRqMLa8ysWS2024072320460.jpg'),
    ('605', '安徽旅游广播', 'http://iovimg.radio.cn/mz/images/202311/0a8265c1-7332-4abf-9a9c-46dc908fb492/default.jpg'),
    ('606', '安徽老年广播', 'https://ytmedia.radio.cn/CCYT%2F202307%2F19%2F14%2Fr40Lbd5da1p3BFPDF0JuyNmJILvsZ5DLnoRWk8Cdfzy2023071914352.jpg'),
    ('607', '安徽戏曲广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F20%2FTWUnd3Dx91UHm2024072320530.jpg'),
    ('619', '新疆维吾尔语综合广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F18%2F16%2F2024071816288.png'),
    ('620', '新疆哈萨克语综合广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F18%2F16%2F4a72024071816626.png'),
    ('621', '新疆蒙古语广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F18%2F16%2Fv7AGE97F7dON5kbIQQjjR4jA0F88GFkUUK6CGV2024071816493.png'),
    ('622', '新疆文化旅游广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F18%2F16%2FdoNRoO8Oa60ijIMr1xRFoJeeA7Wwx153y9IWJu3k0ux2024071816953.png'),
    ('623', '新疆交通广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F18%2F16%2FwIKxVbiyzS361Axyw9Yy2024071816815.png'),
    ('624', '新疆新闻广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F18%2F16%2FVJgbbFFRhREsjVK4qKwEK5kPdL6An637Ooqv1Xa3PTtqUvT2024071816131.png'),
    ('625', '新疆维吾尔语交通文艺广播', 'http://ytdem.radio.cn/oldres/cnvod/audio2017/ondemand/media/1100/20210304/1614823003337.jpg'),
    ('626', '新疆柯尔克孜语综合广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F18%2F16%2Fu9udqwptaQ57VoUvYQUZUDWLcol3AH4CIS1BW9B02024071816832.png'),
    ('627', '西藏藏语广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F23%2FmqcuLUFOybuXzzCIOUDBVbf34RQN6D6Dthc2024091023190.jpg'),
    ('628', '西藏汉语广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F23%2FqAv6NOeU7PXdS2024091023203.jpg'),
    ('633', '山西交通广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F21%2F9Fly6ZMR3DABOGkNg6TqqTDQaWHQNnPLQvnuixFeEN2024091021244.png'),
    ('634', '山西经济广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F21%2FarAnW73P2IHJsInN7kcPLuBwe202409102118.png'),
    ('635', '山西农村广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F21%2FXGXF9K44qhk2024091021902.png'),
    ('636', '山西文艺广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F21%2FVMb1a4TwhXh09GYSErj7qeS1nDDh2L0wnT9az4mr8AS6KV5X2024091021620.png'),
    ('637', '山西音乐广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F21%2FpOVzexZa5ZRYjrMRdYbFpll2phlRHBMGu4Dms2024091021688.png'),
    ('638', '山西故事广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F21%2FmN9LFEf5knXPHkpEh9l2FC1pfiExZDGz5VB8aPhjO2024091021619.png'),
    ('639', '中国之声', 'https://ytmedia.radio.cn/CCYT%2F202302%2F09%2F16%2FooaRWbtET4tHDAMFR2023020916528.png'),
    ('640', '经济之声', 'https://ytmedia.radio.cn/CCYT%2F202302%2F09%2F16%2FUgh1gKpGMpZRjhaxOz3lk4xS2023020916974.png'),
    ('641', '音乐之声', 'https://ytmedia.radio.cn/25010/adfile/202607/02/15/PmRhSKiaYlHv5cKO0e6QZ6VcRauX6H2026070215951.png'),
    ('642', '经典音乐广播', 'https://ytmedia.radio.cn/CCYT%2F202302%2F09%2F17%2FHRdlznt8YcKTRJdZsE8SXJRsFzZaVJlJJ2023020917172.png'),
    ('643', '台海之声', 'https://ytmedia.radio.cn/CCYT%2F202306%2F12%2F18%2FTmqb0FNuYzW6u5Ym7LhxxSemBelX3h7I70gh2023061218805.jpg'),
    ('644', '神州之声', 'https://ytmedia.radio.cn/CCYT%2F202306%2F12%2F18%2F22NcNJxAjbe3NgbLCNZfH6fWW2q6VhCo2W2023061218376.jpg'),
    ('645', '大湾区之声', 'https://ytmedia.radio.cn/CCYT%2F202306%2F12%2F18%2Fzmco8RqfK6wcZu7BZCv2023061218737.jpg'),
    ('646', '香港之声', 'https://ytmedia.radio.cn/CCYT%2F202306%2F12%2F18%2F1E202306121836.jpg'),
    ('647', '民族之声', 'https://ytmedia.radio.cn/25010/adfile/202310/13/16/pUugab0CYIwg1hEFuid2023101316616.jpg'),
    ('648', '文艺之声', 'https://ytmedia.radio.cn/CCYT%2F202302%2F09%2F17%2FyxIcj6Jaem8nTuSZiQGzESHnX2023020917766.png'),
    ('649', '老年之声', 'https://ytmedia.radio.cn/CCYT%2F202302%2F10%2F14%2F9iLXHwkkaOWXQtMFpl2023021014630.png'),
    ('650', '藏语广播', 'https://ytmedia.radio.cn/25010/adfile/202310/13/16/QVkMVRVlYkS5QIqxueAPtPg4hx99yGnmX9QG7Jnzdw2023101316660.jpg'),
    ('651', '维吾尔语广播', 'https://ytmedia.radio.cn/25010/adfile/202310/13/16/Gtr71eiTMz8Lzs5tcaZD4wq2frDAeLqMX3Es90BIk0uCti2023101316420.jpg'),
    ('652', '阅读之声', 'https://ytmedia.radio.cn/CCYT%2F202302%2F09%2F16%2FlcWJLafiqbLLtxsAm8MY0FnXmYrn2JNPV3g1Vze2023020916221.png'),
    ('653', '中国交通广播', 'https://ytmedia.radio.cn/CCYT%2F202505%2F19%2F18%2F8jLzVYGQuoQrHLIljfYQxUeOssaU12f5xAiFGZr2025051918831.jpg'),
    ('654', '中国乡村之声', 'https://ytmedia.radio.cn/25010/adfile/202311/09/17/5FXrZWPJp8CDoNPuD4FeEIZL73X1XbqggPosRo4PYBwasg4w12023110917670.jpg'),
    ('655', '哈萨克语广播', 'https://ytmedia.radio.cn/25010/adfile/202310/13/17/Vdr0aD733JLDXao4HZ5HYR6osONcAvIV1hZRiZOzTon2023101317621.jpg'),
    ('662', 'HITFM劲曲调频', 'https://ytmedia.radio.cn/CCYT%2F202302%2F10%2F14%2F7QyXIJSB7DwFC4PXxDDqFJlas5OczbftVw0D8RyWZIY3M2QN2023021014640.png'),
    ('664', '南海之声', 'https://ytmedia.radio.cn/25010/adfile/202604/10/14/F02h0R2026041014423.jpg'),
    ('689', '轻松调频', 'https://ytmedia.radio.cn/CCYT%2F202302%2F10%2F14%2FHgpJrBSVIU2023021014928.png'),
    ('692', '环球资讯广播', 'https://ytmedia.radio.cn/CCYT%2F202302%2F09%2F16%2F78TPTKDEspxwVe2m9DzSNW2xBHcNHIIUkkF2023020916167.png'),
    ('694', '苏州新闻综合广播', 'http://ytdem.radio.cn/oldres/cnvod/audio2017/ondemand/img/1100/20200326/1585189279973.jpg'),
    ('695', '苏州儿童广播', 'https://ytmedia.radio.cn/CCYT%2F202502%2F19%2F10%2FgATJ3aqHQ62SYxNjA4hbHZGHXIRvRwL3X152m4NKL5l2025021910703.jpg'),
    ('696', '苏州生活广播', 'http://ytmedia.radio.cn/radioLogo/10595203.png'),
    ('697', '苏州都市音乐广播', 'http://ytmedia.radio.cn/radioLogo/10595687.png'),
    ('698', '苏州交通经济广播', 'http://ytdem.radio.cn/oldres/cnvod/audio2017/ondemand/img/1100/20200326/1585189422687.jpg'),
    ('699', '山东综合广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F21%2FwruYen6Yyju7JQoF0CaWOQNKny3fmJuMU2MZkzXmRlXwMaGT2024091021547.jpg'),
    ('701', '山东文艺广播', 'https://ytmedia.radio.cn/CCYT%2F202404%2F09%2F10%2FKh3HLjeS9PGfxJP9TvioVS4oaX2024040910823.png'),
    ('702', '山东音乐广播', 'http://ytdem.radio.cn/oldres/cnvod/audio2017/ondemand/media/1100/20220519/1652949054807.jpg'),
    ('703', '山东经典音乐广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F21%2Fow2XaVnvooGMo5cXcDzOGMp00neuIz2024091021824.jpg'),
    ('705', '无锡新闻广播', 'https://ytmedia.radio.cn/CCYT%2F202307%2F17%2F18%2F24sQmZvRoYgwkw7bBoxc4wmRBUV5cnEHqmqYi3rm3dXd12023071718989.jpg'),
    ('709', '湖州交通文艺广播', 'https://ytmedia.radio.cn/CCYT%2F202408%2F07%2F09%2FvQuLHk0kGuEXPcy2024080709712.jpg'),
    ('711', '湖州经济广播', 'https://ytmedia.radio.cn/CCYT%2F202408%2F07%2F09%2FevIMceBh1RyA5wPf2Fkis7sCya1TrXDUsIKAchHB2024080709612.jpg'),
    ('714', '万州交通广播', 'http://ytmedia.radio.cn/radioLogo/100000016.png'),
    ('728', '广州新闻资讯广播', 'http://ytdem.radio.cn/oldres/cnvod/audio2017/ondemand/media/1100/20220519/1652935803475.jpg'),
    ('729', '广州青少年广播', 'http://ytdem.radio.cn/oldres/cnvod/audio2017/ondemand/media/1100/20210722/1626946818631.png'),
    ('730', '广州金曲音乐广播', 'http://ytdem.radio.cn/oldres/cnvod/audio2017/ondemand/media/1100/20220519/1652935896840.jpg'),
    ('731', '广州交通广播', 'http://ytdem.radio.cn/oldres/cnvod/audio2017/ondemand/media/1100/20220519/1652935852533.jpg'),
    ('734', '英语资讯广播 CGTN Radio', 'https://ytmedia.radio.cn/CCYT%2F202302%2F10%2F14%2FpDZEJjU92023021014157.png'),
    ('770', '石家庄新闻广播', 'https://img-ossimg.ajmide.com/program/1FZGet.png'),
    ('773', '河北农民广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F24%2F22%2FCVPVD2024072422206.jpg'),
    ('777', '石家庄交通广播', 'http://ytmedia.radio.cn/radioLogo/10595680.png'),
    ('778', '河北旅游文化广播', 'https://img-ossimg.ajmide.com/20181120/ts_37.jpg'),
    ('782', '沧州交通音乐广播', ''),
    ('787', '太原音乐广播', 'https://ytmedia.radio.cn/CCYT%2F202408%2F15%2F16%2FoWXqbIreObbG7VPfKZEPI8pqXZEO6i2024081516108.jpg'),
    ('796', '山西健康之声广播', 'https://img-ossimg.ajmide.com/program/1KUTga.png'),
    ('797', '太原交通广播', 'https://ytmedia.radio.cn/CCYT%2F202303%2F01%2F17%2F6zbKLAKDWqq3csAy6ywsiu18KminDYfD2023030117521.png'),
    ('804', 'FM89.2包头交通广播', 'http://ytmedia.radio.cn/radioLogo/10593939.png'),
    ('808', '赤峰交通广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F20%2F16%2FJD6ByidQlMxBAEsc6nJUQzq5c1aznNiEjrZdRJ2024122016883.jpg'),
    ('810', '赤峰农村牧区广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F20%2F16%2FNUKSKG5rRC4gCR3VZ9wf01VOseaqnNbogSzYBlKA2024122016352.jpg'),
    ('821', '沈阳生活广播（金色调频1034）', 'https://ytmedia.radio.cn/CCYT%2F202409%2F04%2F10%2F5a9iKALa7Jtc2024090410282.png'),
    ('822', '沈阳之声', 'https://img-ossimg.ajmide.com/20181120/sh_98.jpg'),
    ('825', '沈阳交通广播（986路上好朋友）', 'https://ytmedia.radio.cn/CCYT%2F202412%2F05%2F10%2FDKxt9D4M0E9ugO2D202412051080.png'),
    ('828', '吉林健康娱乐广播', 'https://img-ossimg.ajmide.com/program/11531-1yZNz6.png'),
    ('829', '吉林资讯广播', 'https://img-ossimg.ajmide.com/program/1K7Mlw.png'),
    ('830', '长春城市生活广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F09%2F16%2FF4VuIfioJdN0Urqj3WVOGl0uC7ap2Zgk9HHzfp7TiMHaH2024120916215.png'),
    ('831', '长春经济广播', 'https://img-ossimg.ajmide.com/program/1IqstP.png'),
    ('832', '长春交通之声', 'https://img-ossimg.ajmide.com/program/1KFosE.png'),
    ('835', '哈尔滨音乐广播', 'https://img-ossimg.ajmide.com/program/19-1fb869b7-3967-4623-b0e1-ef9c209fd6f6.png'),
    ('836', '哈尔滨文艺广播', 'https://img-ossimg.ajmide.com/program/50-9ee2cddb-1a9b-4015-b74c-3e2acef3fd9f.png'),
    ('840', '哈尔滨交通广播', 'https://img-ossimg.ajmide.com/program/1FZhD3.png'),
    ('841', '哈尔滨古典音乐广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F09%2F16%2FKGPzRPS0thx61BLlctcLty305LWThcD2024120916823.png'),
    ('842', '哈尔滨经济广播', 'https://img-ossimg.ajmide.com/program/1Gau0s.png'),
    ('843', '长三角之声', 'https://upload.ajmide.com/p/image/201906/26/DSiQz25yzR1561544632107_399x399.jpg'),
    ('844', '上海故事广播', 'http://ytmedia.radio.cn/radioLogo/10608322.png'),
    ('845', '五星体育广播', 'https://img-ossimg.ajmide.com/program/1CMhRD.png'),
    ('849', '上海新闻广播', 'https://img-ossimg.ajmide.com/program/1HaEA1.png'),
    ('853', '淮安经典992', 'https://ytmedia.radio.cn/CCYT%2F202403%2F01%2F15%2FhcOl9d72024030115473.jpg'),
    ('863', '盐城交通广播', 'https://img-ossimg.ajmide.com/program/1GtIsC.png'),
    ('869', '无锡新闻综合广播', 'https://ytmedia.radio.cn/CCYT%2F202209%2F16%2F14%2FQuZx8CfdgQBvkkr2022091614642.png'),
    ('874', '南京经济广播', 'https://img-ossimg.ajmide.com/program/1IlPav.png'),
    ('875', '南通音乐生活广播', 'https://ytmedia.radio.cn/CCYT%2F202212%2F29%2F14%2Fst52SqsTKd237VGNxUcNe9ZcBy2022122914895.png'),
    ('898', '金华综合广播', 'http://ytmedia.radio.cn/radioLogo/10593535.png'),
    ('901', '台州交通广播', 'https://ytmedia.radio.cn/CCYT%2F202410%2F11%2F11%2FgfNwrEpvcGPabooTjlvX8eUeEvB3hEbNlHmYwfR62024101111249.jpg'),
    ('906', '台州音乐广播', 'https://ytmedia.radio.cn/CCYT%2F202410%2F11%2F11%2FjADBWeFNkZ3b6yFB5qsvw0P0pngX9V5kmSVW2024101111280.jpg'),
    ('917', '湖州综合广播', 'https://img-ossimg.ajmide.com/program/15-ed83bf2c-e1d8-4c3e-825d-29e6635a1efb.png'),
    ('918', '宁波交通广播', 'https://ytmedia.radio.cn/25010/adfile/202604/22/17/5ri1mNROnjv9UJdj6wFrXWXIhRTdu3UamuwTokF2026042217371.jpg'),
    ('923', '宁波音乐广播', 'http://ytmedia.radio.cn/radioLogo/10595462.png'),
    ('930', '宁波新闻综合广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F05%2F18%2FXoX9Gbm9wG8MLa8uQcrGlU3Iu7arjwy8dHJV27U2rRgVjTKmv2024120518857.png'),
    ('931', '宁波经济广播', 'https://img-ossimg.ajmide.com/program/1AXTyx.png'),
    ('952', '福州音乐广播', 'https://img-ossimg.ajmide.com/program/1K7LqI.png'),
    ('955', '福州左海之声', 'http://ytmedia.radio.cn/radioLogo/10593666.png'),
    ('959', '泉州889新闻综合广播', 'https://ytmedia.radio.cn/CCYT%2F202410%2F30%2F09%2FBbyH0N8jTWs3I6f9tm9mTtUhFwpFSdSdosi2024103009603.png'),
    ('960', '福州新闻广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F06%2F19%2FZSz189xGfpLMl2024120619663.jpg'),
    ('988', '德州文艺广播', 'http://ytmedia.radio.cn/radioLogo/10593917.png'),
    ('995', '潍坊交通广播', 'https://img-ossimg.ajmide.com/program/1DNFVa.png'),
    ('1002', '临沂交通旅游广播', 'https://ytmedia.radio.cn/CCYT%2F202408%2F20%2F15%2FZtBY9ml2024082015287.jpg'),
    ('1020', '新乡交通广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F03%2F14%2Fk2024120314475.jpg'),
    ('1023', '河南影视广播·My Radio', 'http://ytmedia.radio.cn/radioLogo/10595132.png'),
    ('1026', '河南农村广播', 'http://ytmedia.radio.cn/radioLogo/10609148.png'),
    ('1032', '宜昌交通广播', 'https://ytmedia.radio.cn/CCYT%2F202207%2F18%2F11%2FMuh9N32022071811117.jpg'),
    ('1040', '武汉交通广播', 'https://img-ossimg.ajmide.com/program/1Cbixh.png'),
    ('1045', '武汉音乐广播', 'https://upload.ajmide.com/p/image/202006/29/XsmFj5xQBQ1593367878253_330x330.jpg'),
    ('1051', '长沙新闻广播', 'https://ytmedia.radio.cn/CCYT%2F202504%2F08%2F12%2FaXw3IMvqYwJTNcAycc8r6v4sMYn942FI2025040812860.jpg'),
    ('1061', '长沙交通广播', 'https://img-ossimg.ajmide.com/program/1FZVax.png'),
    ('1063', '梅州电台综合广播', 'https://ytmedia.radio.cn/25010/adfile/202610/22/14/v9A8EpyBh2n1BRbBxB2g4odU49Ymlun2XnpttybE4k2026102214752.jpg'),
    ('1067', '佛山电台924', 'https://img-ossimg.ajmide.com/program/13664-1yKbIV.png'),
    ('1074', '深圳新闻频率-先锋898', 'https://img-ossimg.ajmide.com/program/9-49f73028-7bb7-4374-ab76-b911c53b984e.png'),
    ('1095', '海口音乐广播', 'https://ytmedia.radio.cn/CCYT%2F202404%2F17%2F11%2FBBmT2fML0AhObLqeUIlASSiEynoNYyoVr7cj2024041711269.jpg'),
    ('1097', '海口旅游交通广播', 'https://ytmedia.radio.cn/CCYT%2F202410%2F01%2F11%2Fg6l1y8Y6QQ2024100111488.jpg'),
    ('1098', '海口综合广播', 'https://img-ossimg.ajmide.com/program/1Iqy8o.png'),
    ('1099', '海南旅游广播', 'https://ytmedia.radio.cn/CCYT%2F202207%2F13%2F11%2FBtNXRtcPRgAAzD2022071311465.png'),
    ('1100', '海南民生广播', 'https://ytmedia.radio.cn/CCYT%2F202206%2F29%2F11%2FHCQurRlPLWTGO30TquXndOBd8HDWr9O4NcUHchrAK2022062911459.png'),
    ('1105', '内江综合广播', 'https://ytmedia.radio.cn/25010/adfile/202609/28/09/Xj0LM1Cv7AYkFlYgnbzV26aUkNYZbMvj8AysQDs2026092809240.jpg'),
    ('1118', '七星关综合广播', 'https://img-ossimg.ajmide.com/program/1KUxtL.png'),
    ('1132', '西安资讯广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F09%2F16%2F8Lb2bJKf67nZFOxL3nXlJ7VwkveMxboU8L42024120916721.png'),
    ('1133', '陕西故事广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F18%2FTRyJg1EjO8K7Cg6IqaHwbbSnu7rNI202409101829.jpg'),
    ('1134', '西安新闻广播', 'http://ytmedia.radio.cn/radioLogo/10595258.png'),
    ('1139', '白银人民广播电台新闻综合广播', 'https://ytmedia.radio.cn/CCYT%2F202411%2F01%2F15%2FqcTSabA2024110115252.png'),
    ('1141', '兰州生活文艺广播', 'https://upload.ajmide.com/p/image/201905/20/Hcd7bm4fEY1558361430248_596x596.png'),
    ('1143', '兰州交通音乐广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F06%2F19%2Fio58K0Kn076pDxABtwyE2024120619869.png'),
    ('1144', '兰州新闻综合广播', 'https://img-ossimg.ajmide.com/program/1KUYvI.png'),
    ('1151', '银川综合广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F11%2F13%2FO64hbkeN7avIE2024091113445.jpg'),
    ('1156', '新疆故事广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F18%2F16%2FiHar3cyghuDWH7EvBBUj3xc72zLAtrnuS6VakyoZxniSDz72024071816806.png'),
    ('1158', '新疆音乐广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F18%2F16%2FdfiZOV211YenkrFcdZmX3edKnpemZJTgW0MxJNlryd6SBI92024071816354.png'),
    ('1160', '新疆老年广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F18%2F16%2FTZN3OipHQjpcfUaS5M2024071816750.png'),
    ('1164', '漯河交通广播', 'https://ytmedia.radio.cn/CCYT%2F202510%2F17%2F09%2FBtgQBewmSlVv4DndOnfxT2025101709240.jpg'),
    ('1205', '泉州904交通广播', 'https://ytmedia.radio.cn/CCYT%2F202410%2F30%2F09%2FTroZnqxyVhdhK202410300907.jpg'),
    ('1206', '畅行876', 'https://img-ossimg.ajmide.com/program/1CYDR2.png'),
    ('1218', '秦皇岛旅游经济广播', 'https://img-ossimg.ajmide.com/program/16959-1FKq9l_500x500.jpg'),
    ('1235', '江西故事广播潮台969', 'https://ytmedia.radio.cn/CCYT%2F202302%2F01%2F11%2F9ZDatL5zsUhW2023020111909.jpg'),
    ('1241', '郑州经济广播', 'http://ytmedia.radio.cn/radioLogo/10592802.png'),
    ('1246', '河南信息广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F24%2F22%2F6is18m2S4vvUIdyslkwjfKTQdz3aOxhvytVQAE2dTc6z60vCc2024072422618.jpg'),
    ('1267', '大连都市之声广播', 'https://ytmedia.radio.cn/CCYT%2F202502%2F27%2F14%2F4wamUwQ6tb0gHWHTP8a417il94gra6DOilHXA2025022714485.png'),
    ('1271', '吉林旅游广播', 'https://img-ossimg.ajmide.com/c_up/22631.jpg'),
    ('1273', '长春乡村戏曲广播', 'https://ytmedia.radio.cn/CCYT%2F202503%2F05%2F16%2F2025030516969.jpg'),
    ('1274', '长春UFM880', 'https://img-ossimg.ajmide.com/program/1IqrMH.png'),
    ('1277', '合肥文艺广播', 'http://ytmedia.radio.cn/radioLogo/10594819.png'),
    ('1286', '贵阳广播电视台综合广播FM102.7', 'https://ytmedia.radio.cn/25010/adfile/202601/27/10/YQiJCAwypzQwENJutLb7l4NFaEOtj2FA1GqmuyK53S2026012710914.jpg'),
    ('1289', '西安交通广播', 'http://ytmedia.radio.cn/radioLogo/10595025.png'),
    ('1291', '陕西秦腔广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F18%2FQNwD8OKXKc7sjk4zOPaKhkCgzXj00DU5fiZqIPXAg9x202409101895.jpg'),
    ('1293', '银川交通音乐广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F11%2F13%2FmH2024091113580.jpg'),
    ('1295', '银川都市经济广播女主播电台', 'https://ytmedia.radio.cn/CCYT%2F202409%2F11%2F13%2Fnhf2024091113472.jpg'),
    ('1300', '呼和浩特交通广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F02%2F15%2FTZRnQX2024090215173.jpg'),
    ('1307', '内蒙古新闻广播', 'https://img-ossimg.ajmide.com/program/2-49d73571-970f-4c8c-bf75-ff8e11496113.png'),
    ('1308', '赤峰综合广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F20%2F16%2FKZ51VzkJdfmUAEyGafLEpkxNQxp8vKVE4ietaons2024122016781.jpg'),
    ('1310', 'KFM981', 'https://img-ossimg.ajmide.com/20181120/yy_90.jpg'),
    ('1311', '动感101', 'https://img-ossimg.ajmide.com/c_up/36567d4883c716eeeb029f2e35c8096e.jpg'),
    ('1312', '上海交通广播', 'https://img-ossimg.ajmide.com/c_up/d36a29c9bd45e1650449776a769daf44.jpg'),
    ('1313', 'Love Radio FM103.7', 'https://upload.ajmide.com/p/image/202004/15/5G4Hbp82Sr1586927372950_950x950.png'),
    ('1314', '上海戏曲广播', 'https://img-ossimg.ajmide.com/c_up/10127.jpg'),
    ('1316', '经典947', 'https://img-ossimg.ajmide.com/c_up/dbca371d60f6380f1a268f8c108de261.jpg'),
    ('1317', '浦江之声广播', 'https://upload.ajmide.com/p/image/202006/09/cGPA8m5kCQ1591686392962_1528x1528.jpg'),
    ('1321', '宿迁交通广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F04%2F10%2F0b1N0jYFd4eCiQpJGXJ3ct5wxJT9eiyda0Km2024120410820.jpg'),
    ('1322', '宿迁综合广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F06%2F17%2Fx5DnTaWnSRgTkzvb2024120617229.jpg'),
    ('1323', '宿迁音乐广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F06%2F17%2FstKvIe67oXSUEdoPJhEa324Ve72024120617283.jpg'),
    ('1330', '重庆之声', 'https://img-ossimg.ajmide.com/program/13154-1yE3bq.png'),
    ('1352', '佛山电台946', 'https://img-ossimg.ajmide.com/program/1E2xCq.png'),
    ('1354', '佛山电台985', 'https://ytmedia.radio.cn/CCYT%2F202411%2F13%2F18%2FNxZCMrcpX202411131823.jpg'),
    ('1391', '哈尔滨综合广播', 'https://img-ossimg.ajmide.com/program/1HXOoZ.png'),
    ('1398', '大理人民广播电台综合广播', 'http://ytdem.radio.cn/oldres/cnvod/audio2017/ondemand/media/1100/20210813/1628846143244.jpg'),
    ('1405', '内蒙古草原之声', 'http://ytmedia.radio.cn/radioLogo/21949712.png'),
    ('1409', '太原经济广播', 'http://ytdem.radio.cn/oldres/cnvod/audio2017/ondemand/media/1100/20210916/1631783176878.jpg'),
    ('1417', '衡阳综合广播', 'http://ytdem.radio.cn/oldres/cnvod/audio2017/ondemand/media/1100/20211008/1633684550780.png'),
    ('1419', '湛江经济广播', 'https://ytmedia.radio.cn/CCYT%2F202411%2F13%2F18%2FmEbzqkJ24PW07f9gPua1UECoFKFaqGOtoIsBBIMLtwE2024111318762.jpg'),
    ('1421', '湛江综合广播', 'https://ytmedia.radio.cn/CCYT%2F202411%2F13%2F18%2FYaYMm7O2024111318302.jpg'),
    ('1428', '云南交通之声', 'http://ytmedia.radio.cn/radioLogo/10609107.png'),
    ('1430', '河北新闻广播', 'https://img-ossimg.ajmide.com/c_up/28792.jpg'),
    ('1431', '长春新闻综合广播', 'http://ytmedia.radio.cn/radioLogo/10609194.png'),
    ('1433', '合肥文旅广播', 'https://ytmedia.radio.cn/CCYT%2F202508%2F01%2F11%2FzvRp0BN8iXNmiVl1kazCqAJaHGknNT8L9Yv9H0PyF2025080111671.jpg'),
    ('1437', '重庆经济广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F03%2F21%2Fr9Lc7LuqqICTmd29Xao1D4nbLvsccvCEB202409032108.png'),
    ('1438', '无锡经济广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F04%2F10%2FBhpzj5ERHez4Y8ATwsZG21qOKaxaYjYyhY3Md2024120410286.jpg'),
    ('1439', '无锡交通广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F04%2F10%2Fc9VBYBTM9ew8KrTFRQSORMQpOXC6Yo2024120410193.jpg'),
    ('1440', '无锡梁溪之声广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F04%2F10%2FcnSdanEfBx9QguKxKhBUyDdLQzpq6Ut5k2024120410152.jpg'),
    ('1441', '无锡都市生活广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F04%2F10%2FxGpBb4MIaiaRAL02024120410548.jpg'),
    ('1442', '无锡音乐广播', 'http://ytdem.radio.cn/oldres/cnvod/audio2017/ondemand/media/1100/20211104/1635994612164.png'),
    ('1468', 'FM100.7咸阳综合广播', 'https://ytmedia.radio.cn/25010/adfile/202605/12/09/q2aoz9LWu4p0UnDBkJD7BZJRnfL1CtCIvvIKPrs52026051209486.jpg'),
    ('1478', '万州综合广播', 'http://iovimg.radio.cn/mz/images/202111/ef4ebec3-d06f-4718-8ea2-12dc1318638b/default.jpeg'),
    ('1521', '长垣综合广播', ''),
    ('1529', '随州综合广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F09%2F16%2FdX24Dgit4Zv4sgLGh2024120916204.jpg'),
    ('1530', '随州交通经济广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F09%2F16%2FpsOShycC202412091653.png'),
    ('1561', '东港融媒综合广播', 'https://ytmedia.radio.cn/CCYT%2F202406%2F14%2F15%2FxCS2b6ljIpv5bWtewmxmhU39ZnZ2BX02024061415510.jpg'),
    ('1576', '胶州875', 'http://iovimg.radio.cn/mz/images/202112/7b12fddd-e2e6-4452-8c24-f6219c290357/default.jpeg'),
    ('1578', '即墨融媒综合广播', 'http://iovimg.radio.cn/mz/images/202308/b8b3a053-44f8-449b-89a4-6d6e964da26b/default.jpg'),
    ('1580', '聊城综合广播', ''),
    ('1583', 'FM898烟台汽车音乐广播', 'https://ytmedia.radio.cn/CCYT%2F202403%2F07%2F09%2Fzt5V2U77plxo7mA7aKnllQ152024030709299.jpg'),
    ('1592', '庆云融媒综合广播', 'https://ytmedia.radio.cn/CCYT%2F202410%2F18%2F09%2FU8e2024101809233.jpg'),
    ('1607', '常州交通广播', 'http://ytdem.radio.cn/oldres/cnvod/audio2017/ondemand/media/1100/20211209/1639031070645.png'),
    ('1608', '常州新闻综合广播', 'http://ytdem.radio.cn/oldres/cnvod/audio2017/ondemand/media/1100/20211209/1639031382402.png'),
    ('1609', '常州经济广播', 'http://ytdem.radio.cn/oldres/cnvod/audio2017/ondemand/media/1100/20211209/1639031666709.jpg'),
    ('1610', '常州音乐广播', 'http://ytdem.radio.cn/oldres/cnvod/audio2017/ondemand/media/1100/20211209/1639032008608.png'),
    ('1637', '滕州新闻综合广播', ''),
    ('1651', '梧州交通音乐广播', 'https://ytmedia.radio.cn/CCYT%2F202411%2F12%2F11%2Fft29HDSRcxUgVuXPHQ3babXPY02024111211263.jpg'),
    ('1652', '梧州综合广播', 'https://ytmedia.radio.cn/CCYT%2F202411%2F12%2F11%2FHDOddvjgMEIm3PmkIWZWCiqCYvN9GOpVbd8Q2024111211752.jpg'),
    ('1653', '梧州生活广播', ''),
    ('1655', '四川南部新闻综合广播', ''),
    ('1656', '四川南部交通音乐广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F05%2F11%2FtvJLGAo3aqrhi2024120511434.png'),
    ('1683', '红河之声', 'https://ytmedia.radio.cn/25010/adfile/202608/21/11/Q6KAfSA6WN8P2026082111566.png'),
    ('1692', '济南交通广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F06%2F19%2F54gR1HIGGz2Qv349ei4LAyghKR4oqBLjZtijV1ANc18hdCnK2024120619635.png'),
    ('1697', '重庆交通广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F03%2F21%2FdgrajHiVrECsv9PBb6Bcbpkc5dRedciLTu2024090321343.png'),
    ('1700', '贵州交通广播', 'https://upload.ajmide.com/p/image/202109/13/340-Nifc57iM6S1631509452670_230x230.png'),
    ('1750', '青州融媒综合广播', 'https://ytmedia.radio.cn/CCYT%2F202502%2F11%2F15%2FYPDWhqAX2025021115218.jpg'),
    ('1774', '潍坊FM100.8城市之声', 'http://iovimg.radio.cn/mz/images/202205/2b560440-ed4c-4fbd-8fb2-b978220c27c3/default.jpeg'),
    ('1779', '焦作交通旅游广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F06%2F09%2FH2024120609716.jpg'),
    ('1782', '乐山音乐交通广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F05%2F11%2FxYK0wE2024120511920.png'),
    ('1783', '乐山综合广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F05%2F11%2FT61EwG1gCQRXx2024120511434.png'),
    ('1819', '阿克苏市1029', 'https://ytmedia.radio.cn/CCYT%2F202412%2F09%2F17%2F33AOQrPCmvpG1kyDp5jYLcoE8vhuXch04MaFgrG94v2024120917977.png'),
    ('1835', '好音乐102.3', 'https://ytmedia.radio.cn/CCYT%2F202507%2F11%2F15%2FI7Xd0FyzaVnBbh75Y0027PUw02025071115904.jpg'),
    ('1842', '国风国潮FM105.9', 'https://ytmedia.radio.cn/CCYT%2F202409%2F05%2F11%2Fn2024090511816.jpg'),
    ('1847', '惠州交通广播FM988', 'https://ytmedia.radio.cn/CCYT%2F202411%2F20%2F17%2FY2024112017715.jpg'),
    ('1877', '德宏广播电视台综合广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F09%2F17%2FDMZN87AJjU457LDniSPk0YBnCbWSnJySC3QnMvHRoI3PH2024120917527.jpg'),
    ('1878', '德宏交通广播', 'https://ytmedia.radio.cn/CCYT%2F202410%2F22%2F17%2F7Yz3TH8Lu5Vbx0hSJA75dfC8fxp3x1CQLuUpZPkeK202410221753.jpg'),
    ('1892', '泉州1059刺桐之声', 'https://ytmedia.radio.cn/CCYT%2F202410%2F30%2F09%2F8IZZb2024103009729.jpg'),
    ('1908', '日照交通生活广播', ''),
    ('1913', '贵港综合广播·金曲1019', 'https://ytmedia.radio.cn/CCYT%2F202412%2F09%2F17%2Fqn2024120917693.png'),
    ('1915', '海口生活广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F31%2F16%2FUiYOSv2JJ9Zgi6p2024073116546.jpg'),
    ('1919', '渭南交通广播', 'https://ytmedia.radio.cn/CCYT%2F202410%2F18%2F18%2F9RSWLDxVLJADnrRKUyqzkagJ2024101818817.jpg'),
    ('1920', '渭南综合广播', ''),
    ('1921', '渭南交通广播', 'https://ytmedia.radio.cn/CCYT%2F202410%2F18%2F18%2FR2024101818411.jpg'),
    ('1948', '黄冈新闻综合广播', 'http://ytmedia.radio.cn/radioLogo/100000161.png'),
    ('1949', '黄冈交通音乐广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F09%2F16%2FdRw9T6ZpVZofzndb3pgjRdQ2jgDJ1R9XsiVHF44342024120916994.png'),
    ('1963', '鸡西交通广播', 'https://ytmedia.radio.cn/CCYT%2F202411%2F22%2F17%2FuSb1oJT3QOrtwqZYq202411221767.jpg'),
    ('1964', '鸡西综合广播', 'https://ytmedia.radio.cn/CCYT%2F202411%2F22%2F17%2FBwnTGfMpbkPW2bAEMK9NPO2dWULfbks2024112217370.jpg'),
    ('1965', 'FM995乐清综合广播', 'http://ytmedia.radio.cn/radioLogo/100000495.png'),
    ('1979', '潍坊经济广播', 'https://ytmedia.radio.cn/CCYT%2F202408%2F16%2F17%2FaJ9zuC0e9vnMOQksT2Rp4KvDRjIFhTJL02024081617467.png'),
    ('1989', '巴彦淖尔交通广播', 'http://iovimg.radio.cn/mz/images/202203/c932b8c8-f25a-49f7-9f60-47e205e8a86c/default.png'),
    ('1993', '锦州广播电视台交通广播', 'https://ytmedia.radio.cn/CCYT%2F202505%2F23%2F14%2F8wjDsKyMgfMxG7VsS6fzeCJtTRWRXARa5Vc2025052314743.jpg'),
    ('2017', '潍坊新闻广播', 'https://ytmedia.radio.cn/CCYT%2F202408%2F16%2F17%2FqaRmkwwz6IJeYvdlPnr2DpuXzbH2024081617828.png'),
    ('2020', '项城交通广播FM93.6', 'https://ytmedia.radio.cn/CCYT%2F202409%2F04%2F16%2FfcwGT6tDCPO5HOFx67H2RxP9GVMbnd7yZXJ202409041609.jpg'),
    ('2032', '克拉玛依融媒FM92.6综合广播', 'https://ytmedia.radio.cn/CCYT%2F202407%2F23%2F14%2FuyQtxyZRDCzeVY3PUmLcvjATVmIwNHd202407231445.jpg'),
    ('2036', '昌吉州融媒体中心综合广播', ''),
    ('2054', '广西综合广播', ''),
    ('2147', '赤峰蒙古语综合广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F20%2F16%2F0qKodWqy1V1QJUaJUJCcHoK4z4ANfAjAoJs8ntHZ99fv63p2024122016420.jpg'),
    ('2179', '潍坊音乐广播', 'https://ytmedia.radio.cn/CCYT%2F202408%2F16%2F17%2F3Fhywr9zyG5cgsmUIFbAqlWELLXz4ajLM172024081617629.png'),
    ('2230', '山西综合广播', 'https://img-ossimg.ajmide.com/program/1KFFy5.png'),
    ('2233', '大连交通广播', 'https://ytmedia.radio.cn/CCYT%2F202502%2F27%2F14%2F6fobsUCzwz5q202502271418.png'),
    ('2241', '西藏康巴语广播', 'https://ytmedia.radio.cn/CCYT%2F202409%2F10%2F23%2FjZ87Dh2024091023313.jpg'),
    ('2243', '西藏都市生活广播', 'https://img-ossimg.ajmide.com/program/14063-1yPAHn.png'),
    ('2246', '义乌新闻广播', ''),
    ('2247', '义乌交通广播', ''),
    ('2257', '张家港市融媒体中心综合广播', ''),
    ('2297', '凉山综合广播', 'https://ytmedia.radio.cn/CCYT%2F202412%2F05%2F11%2FxO1pNlZf1OIMBobCJh8ubSv2024120511461.png'),
    ('2315', '929德州文艺广播', 'https://ytmedia.radio.cn/CCYT%2F202502%2F25%2F09%2FSNs8Q2k7AYsNmOlG0hUv1pDi7hFF77Lho1qenqHyOKxAo2025022509347.jpg'),
    ('2408', '喀什广播电视台综合广播', 'https://ytmedia.radio.cn/CCYT%2F202206%2F13%2F11%2FhpGoGg2022061311467.png'),
    ('2422', '开封祥符广播919', 'https://ytmedia.radio.cn/CCYT%2F202311%2F23%2F15%2FdIkZ2023112315775.png'),
    ('2442', '禹州广播电视台FM93.4', 'https://ytmedia.radio.cn/CCYT%2F202403%2F05%2F16%2F45cJP2024030516640.jpg'),
    ('2443', '台山人民广播电台', 'http://ytmedia.radio.cn/radioLogo/100000898.png'),
    ('2465', '大庆音乐广播', 'http://iovimg.radio.cn/mz/images/202403/fe88d85c-0d18-4d42-aa0f-0c141e102b61/default.jpg'),
    ('2467', '大庆综合广播', 'http://iovimg.radio.cn/mz/images/202403/d918bc07-99e5-4914-925b-2702e06f1813/default.jpg'),
    ('2507', '东海994', 'https://ytmedia.radio.cn/CCYT%2F202412%2F04%2F10%2FMI476Qny2IsYQRyZD7fzmRHEYPnkPT4y2024120410515.jpg'),
    ('2559', '阜南人民广播电台', 'https://ytmedia.radio.cn/25010/adfile/202310/17/10/K1ncXNQzAZ2023101710715.png'),
    ('3270', '江陵综合广播', 'https://ytmedia.radio.cn/CCYT%2F202402%2F21%2F15%2FQYVG18F3VfrymkUAqdpJsFCCBcG2PZ9uMm40qcLpy2024022115137.png'),
    ('3284', '吉林音乐广播', 'https://ytmedia.radio.cn/CCYT%2F202408%2F23%2F21%2FfHGi1gW2024082321306.png'),
    ('3285', '肇庆高新区广播', 'https://ytmedia.radio.cn/CCYT%2F202411%2F13%2F18%2FKHKAPp14lJCu2IR48j2f1mEaWjPLLc2024111318770.jpg'),
    ('3286', '喀什市融媒体中心综合广播', 'https://ytmedia.radio.cn/CCYT%2F202404%2F25%2F17%2FXGjaNmuE720pZzl920ArQ7m2024042517278.PNG'),
    ('3287', '珠海音乐广播915', 'https://ytmedia.radio.cn/CCYT%2F202411%2F20%2F11%2FIdHnknq5TAS4coDjBeIgDwLQdTx2024112011977.jpg'),
    ('3289', '新泰广播电台调频89.6', 'https://ytmedia.radio.cn/25010/adfile/202605/09/17/VBR6fAGgt3kJHF3Rp8vFrZYbhCdp44Edh8jB5qe2026050917677.jpg'),
    ('3291', '年代音乐105.6', 'https://ytmedia.radio.cn/CCYT%2F202407%2F24%2F13%2FkZgVhbRcuJpQAKVLoq3UxzlT0bIjy352vGbIsn2024072413178.jpg'),
    ('3294', '兴宁市融媒体中心综合广播', 'https://ytmedia.radio.cn/25010/adfile/202410/15/11/aEX2024101511883.png'),
    ('3303', '1079音乐有话说', 'https://ytmedia.radio.cn/25010/adfile/202412/27/11/Fuw4OJItJ4q82024122711770.png'),
    ('3304', '公安交警之声', 'https://ytmedia.radio.cn/CCYT%2F202412%2F31%2F15%2FqgQlkRNGhA2EkXmIzZP1Z7qoDexuYXagBqRk5hzjApiL2024123115604.jpg'),
    ('3307', '五峰综合广播', 'https://ytmedia.radio.cn/CCYT%2F202504%2F10%2F16%2FXGWMoEBOengvtpFSfTGV07lzz2025041016867.jpg'),
    ('3309', '赣榆区融媒体中心综合广播', 'https://ytmedia.radio.cn/CCYT%2F202503%2F30%2F19%2Ffk7yvnfakA4mLYS0jMniXKopipYnVeLd1m1IVICiY892025033019223.jpg'),
    ('3334', 'FM94.9包头综合广播', 'https://ytmedia.radio.cn/CCYT%2F202509%2F08%2F17%2FsednUx3zZ1QFfPPxxB5LxVWZGSP65P5qtagq202509081733.png'),
    ('3337', '定州融媒体中心综合广播', 'https://ytmedia.radio.cn/CCYT%2F202511%2F18%2F09%2FbFb2025111809354.jpg'),
]


def log(msg):
    print(msg, file=sys.stderr, flush=True)


def tvg_id(bid):
    return "fm-%s" % bid


# ---------------------------------------------------------------- 解析
TITLE_KEYS = ("programName", "programmeName", "broadcastProgramName",
              "programTitle", "name", "title")
START_KEYS = ("startTime", "beginTime", "start_time", "programStartTime",
              "startDateTime", "beginDateTime")
END_KEYS = ("endTime", "programEndTime", "end_time", "endDateTime")
DESC_KEYS = ("programIntroduce", "introduce", "desc", "description",
             "synopsis", "content", "programDesc")
DATE_KEYS = ("date", "programDate", "playDate", "day", "showDate",
             "datetime")
NEST_KEYS = ("progamlist", "programList", "list", "programs", "programmes",
             "items", "con", "data")
REPLAY_KEYS = ("playUrl", "replayUrl", "audioUrl", "programPlayUrl",
               "broadcastPlayUrl", "listenUrl", "url")


def parse_time(v, day=None):
    """节目时间 -> aware datetime(CST). 接受 epoch 秒/毫秒、日期时间串、HH:MM."""
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        ts = float(v)
        if ts > 1e12:      # 毫秒
            ts /= 1000.0
        elif ts > 1e10:    # 毫秒 (短)
            ts /= 1000.0
        try:
            return dt.datetime.fromtimestamp(ts, CST)
        except (OverflowError, OSError, ValueError):
            return None
    s = str(v).strip()
    if not s:
        return None
    if s.isdigit():
        return parse_time(int(s), day)
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S",
                "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M",
                "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M:%S%z",
                "%Y-%m-%d", "%Y/%m/%d"):
        try:
            d = dt.datetime.strptime(s, fmt)
            return d.replace(tzinfo=CST)
        except ValueError:
            continue
    # "HH:MM" / "HH:MM:SS": 挂到当天的日期上
    for fmt in ("%H:%M:%S", "%H:%M"):
        try:
            t = dt.datetime.strptime(s, fmt).time()
            base = day or dt.datetime.now(CST)
            return dt.datetime.combine(base.date(), t, CST)
        except ValueError:
            continue
    return None


def pick(item, keys):
    for k in keys:
        v = item.get(k)
        if v not in (None, ""):
            return v
    return None


def extract_programs(node, day=None, out=None):
    """con[] 递归拍平 -> [(start, stop, title, desc, has_replay)].

    字段名按 2026-12-07 实测口径 (节目名/起止/回听) 宽松匹配:
    标题/起止/简介/回听各有一组候选键, 任一命中即用; 未知字段原样忽略,
    --probe 可打印原始条目核对. 跨天时 con 可能按天分组 (条目带日期
    或嵌套 list), 日期作 HH:MM 的挂靠日.
    """
    if out is None:
        out = []
    if isinstance(node, list):
        for it in node:
            extract_programs(it, day, out)
        return out
    if not isinstance(node, dict):
        return out
    anchor = day
    for k in DATE_KEYS:
        d = parse_time(node.get(k))
        if d is not None:
            anchor = d
            break
    nested = None
    for k in NEST_KEYS:
        v = node.get(k)
        if isinstance(v, (list, dict)):
            nested = v
            break
    if nested is not None:
        extract_programs(nested, anchor, out)
        # 嵌套之外本条也可能自带节目字段, 继续往下判, 不直接 return
    title = pick(node, TITLE_KEYS)
    st = parse_time(pick(node, START_KEYS), anchor)
    et = parse_time(pick(node, END_KEYS), anchor)
    if title and st and et:
        if et <= st:  # 跨零点节目: 结束时间在次日
            et += dt.timedelta(days=1)
        desc = pick(node, DESC_KEYS)
        replay = pick(node, REPLAY_KEYS)
        out.append((st, et, str(title).strip(),
                    str(desc).strip() if desc else "",
                    bool(replay)))
    return out


# ---------------------------------------------------------------- 请求
def fetch_programmes(bid, startdate, enddate):
    """一次 POST 拉一台指定日期段的节目单, 返回 (con 原始值, des 文案)."""
    post = urllib.parse.urlencode({
        "startdate": startdate,
        "enddate": enddate,
        "broadCastId": str(bid),
    }).encode()
    last_err = None
    for attempt in range(1, MAX_RETRY + 1):
        try:
            req = urllib.request.Request(API, data=post, method="POST",
                                         headers=HEADERS)
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                j = json.loads(r.read().decode("utf-8", "ignore"))
            return j.get("con"), j.get("des")
        except Exception as e:
            last_err = e
            if attempt < MAX_RETRY:
                time.sleep(RETRY_BACKOFF * attempt + random.uniform(0, 2))
    raise RuntimeError("请求失败(已重试 %d 次): %s" % (MAX_RETRY, last_err))



def load_state(path):
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def save_state(path, state):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def fmt(t):
    return t.strftime("%Y%m%d%H%M%S %z")


def build_xmltv(channels, programmes_by_id):
    tv = ET.Element("tv", {
        "generator-info-name": "fm_epg_standalone.py",
        "source-info-name": "fm",
    })
    by_id = {c["id"]: c for c in channels}
    for c in channels:
        ch_el = ET.SubElement(tv, "channel", {"id": tvg_id(c["id"])})
        dn = ET.SubElement(ch_el, "display-name", {"lang": "zh"})
        dn.text = c["name"]
        logo = c["logo"]
        if isinstance(logo, str) and logo.startswith(("http://", "https://")):
            ET.SubElement(ch_el, "icon", {"src": logo})
    for bid, progs in programmes_by_id.items():
        seen = set()
        for st, et, title, desc, _replay in sorted(progs):
            if et <= st:
                continue
            key = (st, title)
            if key in seen:
                continue
            seen.add(key)
            pr = ET.SubElement(tv, "programme", {
                "start": fmt(st), "stop": fmt(et),
                "channel": tvg_id(bid),
            })
            t = ET.SubElement(pr, "title", {"lang": "zh"})
            t.text = title
            if desc:
                d = ET.SubElement(pr, "desc", {"lang": "zh"})
                d.text = desc
    tree = ET.ElementTree(tv)
    if hasattr(ET, "indent"):
        ET.indent(tree, space="  ")
    return tree



def select_channels(channels, only):
    if not only:
        return channels
    tokens = set()
    for t in only.split(","):
        t = t.strip()
        if t:
            tokens.add(t.lower().replace("fm-", ""))
    return [c for c in channels if c["id"] in tokens or
            tvg_id(c["id"]).lower() in tokens]


def generate(channels, back, days, state, out_path,
             force_ids=None, state_path=None, workers=8):
    today = dt.datetime.now(CST).date()
    start_d = today - dt.timedelta(days=back)
    end_d = today + dt.timedelta(days=days - back - 1)
    startdate = start_d.strftime("%Y-%m-%d")
    enddate = end_d.strftime("%Y-%m-%d")
    print("日期段 %s ~ %s (共 %d 天), %d 台, 并发 %d 路"
          % (startdate, enddate, (end_d - start_d).days + 1,
             len(channels), workers))
    programmes_by_id = {}
    ok = fail = empty = total_progs = replay_n = 0
    ch_state = state.setdefault("channels", {})
    excluded = state.setdefault("excluded", {})
    force_ids = force_ids or set()
    skipped = 0
    include = {}            # bid -> 是否进输出 XML
    window_key = [startdate, enddate]
    todo = []
    for i, c in enumerate(channels, 1):
        bid = c["id"]
        if bid in excluded and bid not in force_ids:
            skipped += 1
            continue
        cached = ch_state.get(bid)
        if (bid not in force_ids and cached and cached.get("ok")
                and cached.get("window") == window_key
                and cached.get("prog_list")):
            progs = [(dt.datetime.fromisoformat(a),
                      dt.datetime.fromisoformat(b), t, d, r)
                     for a, b, t, d, r in cached["prog_list"]]
            programmes_by_id[bid] = progs
            total_progs += len(progs)
            replay_n += sum(1 for p in progs if p[4])
            ok += 1
            include[bid] = True
            print("[%d/%d] %s %s (缓存 %d 条)"
                  % (i, len(channels), bid, c["name"], len(progs)))
            continue
        todo.append(c)

    lock = threading.Lock()
    done = [0]

    def work(c):
        nonlocal ok, fail, empty, total_progs, replay_n
        bid = c["id"]
        try:
            con, _des = fetch_programmes(bid, startdate, enddate)
            progs = extract_programs(con)
            err = None
        except Exception as e:
            progs, err = None, e
        with lock:
            done[0] += 1
            n = done[0]
            if err is None:
                programmes_by_id[bid] = progs
                total_progs += len(progs)
                replay_n += sum(1 for p in progs if p[4])
                if progs:
                    ok += 1
                    excluded.pop(bid, None)
                    include[bid] = True
                else:
                    empty += 1
                    excluded[bid] = {"name": c["name"],
                                     "reason": "窗口内 0 条节目",
                                     "at": dt.datetime.now(CST).isoformat()}
                ch_state[bid] = {"name": c["name"], "logo": c["logo"],
                                 "ok": True, "progs": len(progs),
                                 "window": window_key,
                                 "prog_list": [[p[0].isoformat(),
                                                p[1].isoformat(), p[2], p[3],
                                                bool(p[4])] for p in progs]}
                print("[%d/%d] %s %s (%d 条)"
                      % (n, len(todo), bid, c["name"], len(progs)),
                      flush=True)
            else:
                fail += 1
                include[bid] = True
                ch_state[bid] = {"name": c["name"], "logo": c["logo"],
                                 "ok": False, "error": str(err)[:200]}
                log("[%d/%d] %s %s 失败: %s"
                    % (n, len(todo), bid, c["name"], err))
            if state_path and n % 20 == 0:
                save_state(state_path, state)
        # 每路保持原串行节奏 (0.5~1.5 秒), 靠路数提速, 不加密请求密度
        time.sleep(random.uniform(SLEEP_MIN, SLEEP_MAX))

    if todo:
        with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
            list(ex.map(work, todo))
    out_channels = [c for c in channels if include.get(c["id"])]
    tree = build_xmltv(out_channels, programmes_by_id)
    tree.write(out_path, encoding="utf-8", xml_declaration=True)
    state["last_run"] = {
        "startdate": startdate, "enddate": enddate,
        "channels": len(channels), "ok": ok, "empty": empty, "fail": fail,
        "skipped_excluded": skipped, "excluded_total": len(excluded),
        "programmes": total_progs, "with_replay": replay_n,
        "at": dt.datetime.now(CST).isoformat(),
    }
    print("完成: %s (有节目 %d / 无节目 %d / 失败 %d, 共 %d 条节目, "
          "其中 %d 条带回听; 跳过已排除 %d, 累计排除 %d)"
          % (out_path, ok, empty, fail, total_progs, replay_n,
             skipped, len(excluded)))
    return state["last_run"]



def main(argv=None):
    ap = argparse.ArgumentParser(description="央广 radio.cn 节目单 -> XMLTV (单文件版, 374 台内置)")
    ap.add_argument("--out", default=None,
                    help="输出 XML 路径 (默认脚本同目录 fm_epg.xml)")
    ap.add_argument("--back", type=int, default=0, help="往前几天 (默认 0)")
    ap.add_argument("--days", type=int, default=2,
                    help="总天数, 含往前 (默认 2: 今天和明天)")
    ap.add_argument("--only", default=None,
                    help="只抓指定台: 台号或 fm-641, 逗号分隔")
    ap.add_argument("--workers", type=int, default=8,
                    help="并发路数 (默认 8, 每路保持 0.5~1.5 秒间隔)")
    ap.add_argument("--serve", type=int, default=0,
                    help="HTTP 服务端口 (定时 6 小时重跑, /fm_epg.xml)")
    args = ap.parse_args(argv)

    here = os.path.dirname(os.path.abspath(__file__))
    out_path = args.out or os.path.join(here, "fm_epg.xml")
    state_path = os.path.join(os.path.dirname(os.path.abspath(out_path)),
                              "fm_epg.state.json")

    channels = [{"id": bid, "name": name, "logo": logo}
                for bid, name, logo in CHANNELS]
    channels = select_channels(channels, args.only)
    if not channels:
        print("频道表为空或 --only 无匹配", file=sys.stderr)
        sys.exit(1)
    state = load_state(state_path)

    force = {c["id"] for c in channels} if args.only else None

    def run_once():
        generate(channels, args.back, args.days, state, out_path,
                 force_ids=force, state_path=state_path,
                 workers=args.workers)
        save_state(state_path, state)

    run_once()
    if args.serve:
        def loop():
            while True:
                time.sleep(6 * 3600)
                try:
                    run_once()
                except Exception as e:
                    log("定时重跑失败: %s" % e)
        threading.Thread(target=loop, daemon=True).start()
        os.chdir(os.path.dirname(out_path) or ".")
        print("服务: http://0.0.0.0:%d/fm_epg.xml" % args.serve)
        ThreadingHTTPServer(("0.0.0.0", args.serve),
                            SimpleHTTPRequestHandler).serve_forever()


if __name__ == "__main__":
    main()
