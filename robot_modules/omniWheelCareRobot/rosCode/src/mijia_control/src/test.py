#! /usr/bin/env python
# -*- coding: utf-8 -*-
# 测试用代码
from requests import get
import re
pattren=re.compile(r'(?<="smoke_density":)\d+\.?\d*')
url = "http://192.168.10.3:8123/api/states/sensor.0x54ef4410007a6c93_smoke_density"
headers = {
    "Authorization": "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiI2MDIzODkxOGJlOWI0YjhjYjE1ZDBhY2Q0ODU1NjdmNCIsImlhdCI6MTY4NDMwOTE0MywiZXhwIjoxOTk5NjY5MTQzfQ.CnIFvf9TvnUCf99qTqX37bwfXwN4qM3lNR3NKtqm9V4",
    "content-type": "application/json",
}

response = get(url, headers=headers)
print(pattren.findall(response.text)[0])
# print(response.text)




