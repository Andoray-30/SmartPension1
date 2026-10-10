#! /usr/bin/env python
# -*- coding: utf-8 -*-

# 需求：把代码整合到一个代码里面（节点唯一方便整体调控），节点名：home_assistant
# 器件：post开关，灯，get温湿度，开关和灯的状态,门窗的状态
# 固定话题名：1.话题比如给1，2，3对应不同的过程   
# topic_name:1.post_switch附带就get发出来（开关-->电磁阀）
#                           2.post_light附带就get发出来（灯光）
#                           3.post_curtain(窗帘)

#                           4.get_temperature（温度）////
#                           5.get_humidity（湿度）   ////
#                           6.get_illuminance(光强)
#                           7.post_curtain(窗帘)
#                           8.get_smoke(烟雾)
import rospy
from requests import post
from requests import get
from requests.exceptions import RequestException
from std_msgs.msg import Int32
from std_msgs.msg import String
temp = 0
# 发布温湿度数据
hpub = rospy.Publisher("getHumidity",Int32,queue_size=50) 
tpub = rospy.Publisher("getTemperature",Int32,queue_size=50)
# 光照强度
ipub  = rospy.Publisher("getIlluminance",Int32,queue_size=50)
# 烟雾
spub = rospy.Publisher("getSmoke",String,queue_size=50)
# 语音
vpub  = rospy.Publisher("voiceWords",String,queue_size=50)
# 这是目标模型当sub到对应pub时就会执行对应的post或者get

#风扇开关控制
def switchCallback(msg):
#  msg.data = 1
 url1= "http://"+home_ip+"/api/services/switch/turn_on"
 url2= "http://"+home_ip+"/api/services/switch/turn_off"

 headers = {
    "Authorization":token}
 data1= {"entity_id": switch_id}
 if(msg.data >= 0 and msg.data <=5):
    response = post(url1, headers=headers, json=data1)
    rospy.loginfo("electricfan_turn_on")
 if(msg.data >= 6):
     response = post(url2, headers=headers, json=data1)
     rospy.loginfo("electricfan_turn_off")

# 电池法 
def dianchiCallback(msg):
#  msg.data = 1
 url1= "http://"+home_ip+"/api/services/switch/turn_on"
 url2= "http://"+home_ip+"/api/services/switch/turn_off"

 headers = {
    "Authorization":token}
 data1= {"entity_id": dianchi_id}
 if(msg.data >= 0 and msg.data <=5):
    response = post(url1, headers=headers, json=data1)
    rospy.loginfo("electricswitch_turn_on")
 if(msg.data >= 6):
     response = post(url2, headers=headers, json=data1)
     rospy.loginfo("electricswitch_turn_off")
    

# 灯光控制
def lightCallback(msg):

  url3 = "http://"+home_ip+"/api/services/light/turn_on"
  url4 = "http://"+home_ip+"/api/services/light/turn_off"
  headers = {
    "Authorization":token}
# 0-5is turn on || 6 - is turn off
  data2 = {"entity_id":light_id}

  if(msg.data >= 0 and msg.data<=5):
    response = post(url3, headers=headers, json=data2)
    rospy.loginfo("light_turn_on")
  if(msg.data >= 6):
     response = post(url4, headers=headers, json=data2)
     rospy.loginfo("light_turn_off")

# 温湿度获取
# temp = 2
def humidityCallback(msg):
 
  url6 = "http://"+ home_ip+"/api/states/"+ humidity_id
  headers = {
    "Authorization": token,
    "content-type": "application/json",
   }
  du1= rospy.Duration(0.2)
  msg1 = Int32()
  rate = rospy.Rate(1)
  response = get(url6, headers=headers)
  j='"humidity":'
  for a in range(len(response.text)):
    if response.text[a:a+11]==j:
          
          msg1.data =int(response.text[a+11:a+13])
  rospy.sleep(du1)      
  hpub .publish(msg1)

  msg2 =Int32()
  t='"temperature":'
  for i in range(len(response.text)):
    if response.text[i:i+14]==t:
      msg2.data = int(response.text[i+14:i+16])
  rospy.sleep(du1)
  tpub .publish(msg2)
 
  words = String()
  words.data = "温度"
  rospy.sleep(du1)
  vpub.publish(words.data)
  rospy.loginfo("humidity:%s,temperature:%s",msg1.data,msg2.data)
  rate.sleep()

  # rospy.set_param("temp",temp)

# 光强获取
def illuminanceCallback(msg):
  url6 = "http://"+home_ip+"/api/states/"+illuminance_id
  headers = {
      "Authorization": token,
    "content-type": "application/json",
   }
  du = rospy.Duration(0.2)
  msg3 = Int32()
  rate = rospy.Rate(1)

  response = get(url6, headers=headers)
  m ='"illuminance":'
  for a in range(len(response.text)):
         if response.text[a:a+14]==m:
            msg3.data =int(response.text[a+14:a+17])
  rospy.sleep(du)        
  ipub .publish(msg3.data)

  words = String()
  words.data = "光强"
  rospy.sleep(du)
  vpub.publish(words.data)
  rospy.loginfo("illuminance:%s",msg3.data)
  rate.sleep()

  rate.sleep()

  # 窗帘控制
def curtainCallback(msg):
   url3 = "http://"+home_ip+"/api/services/cover/open_cover"
   url4 = "http://"+home_ip+"/api/services/cover/close_cover"
   headers = {
    "Authorization": token
}
# 0-5is turn on || 6 - is turn off
   data2 = {"entity_id":curtain_id}

   if(msg.data >= 0 and msg.data<=5):
    response = post(url3, headers=headers, json=data2)
    rospy.loginfo("curtain_open")
   if(msg.data >= 6):
     response = post(url4, headers=headers, json=data2)
     rospy.loginfo("curtain_close")

# 烟雾
def smokeCallback(msg):
  # Home Assistant /api/states/<entity_id> returns the value in "state".
  # Keep the existing String topic contract; failures must not mean no smoke.
  url6 = "http://" + home_ip + "/api/states/" + smoke_id
  headers = {"Authorization": token, "content-type": "application/json"}
  msg4 = String()
  msg4.data = "smoke:unknown"
  response = None
  try:
    response = get(url6, headers=headers, timeout=(3, 5), allow_redirects=False)
    if response.status_code != 200:
      raise ValueError("Home Assistant returned a non-200 status")
    payload = response.json()
    if not isinstance(payload, dict) or payload.get("entity_id") != smoke_id:
      raise ValueError("Unexpected Home Assistant entity response")
    state = payload.get("state")
    if state == "on":
      msg4.data = "smoke:true"
    elif state == "off":
      msg4.data = "smoke:false"
    else:
      raise ValueError("Smoke state is unavailable or unsupported")
    rospy.loginfo("%s (entity=%s)", msg4.data, smoke_id)
  except (RequestException, ValueError, TypeError) as error:
    status = response.status_code if response is not None else "no response"
    # Never log authorization headers or the response body.
    rospy.logwarn("Smoke read failed: %s; HTTP=%s; entity=%s; state unknown",
                  type(error).__name__, status, smoke_id)
  spub.publish(msg4)

if __name__ == '__main__':
     rospy.init_node("home_assistant")

     rospy.Subscriber("post_switch", Int32, switchCallback)
     rospy.Subscriber("post_light", Int32,lightCallback)
     rospy.Subscriber("post_curtain", Int32,curtainCallback)
     rospy.Subscriber("post_dianchi", Int32,dianchiCallback)
    #  rospy.Subscriber("get_temperature", String,tempCallback)
     rospy.Subscriber("get_humidity", String,humidityCallback)
    #  rospy.Subscriber("get_door", String,ecCallback)
     rospy.Subscriber("get_illuminance", String,illuminanceCallback)
     rospy.Subscriber("get_smoke", String,smokeCallback)
     home_ip = rospy.get_param("home_ip")
     token = rospy.get_param("token")

     light_id =rospy.get_param("light_id")
     switch_id=rospy.get_param("switch_id")
     temperature_id = rospy.get_param("temperature_id")
     humidity_id = rospy.get_param("humidity_id")
     dianchi_id=rospy.get_param("dianchi_id")
     illuminance_id=rospy.get_param("illuminance_id")
     curtain_id=rospy.get_param("curtain_id")
     smoke_id=rospy.get_param("smoke_id")

    #  rospy.set_param("temp",temp)
     rospy.spin()
    