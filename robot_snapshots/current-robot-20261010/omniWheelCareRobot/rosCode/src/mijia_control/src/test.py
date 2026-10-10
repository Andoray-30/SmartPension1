#! /usr/bin/env python
# -*- coding: utf-8 -*-
# 测试用代码
from requests import get

url = "http://192.168.1.143:8123/api/states/sensor.0x00124b002a4e2113_humidity"
headers = {
    "Authorization": "Bearer TOKEN_REDACTED",
    "content-type": "application/json",
}

response = get(url, headers=headers)
print(response.text)




