#!/usr/bin/python2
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
from std_msgs.msg import Int32
from std_msgs.msg import String
from std_msgs.msg import Float32
import re
import math

def read_numeric_state(entity_id):
  """Read JSON, not a formatting-dependent regex; never publish invalid data."""
  try:
    response = get("http://" + home_ip + "/api/states/" + entity_id,
                   headers={"Authorization": token}, timeout=(3, 8))
    response.raise_for_status()
    value = float(response.json()["state"])
    if math.isnan(value) or math.isinf(value):
      raise ValueError("non-finite state")
    return value
  except Exception as error:
    # Do not log headers, credentials, or response bodies.
    rospy.logerr("Home Assistant read failed for %s (%s)", entity_id,
                 type(error).__name__)
    return None
temp = 0
# 发布温湿度数据
hpub = rospy.Publisher("getHumidity",Float32,queue_size=50) 
tpub = rospy.Publisher("getTemperature",Float32,queue_size=50)
# 光照强度
ipub  = rospy.Publisher("getIlluminance",Int32,queue_size=50)
# 烟雾
spub = rospy.Publisher("getSmoke",Int32,queue_size=50)
# 语音
vpub  = rospy.Publisher("voiceWords",String,queue_size=50)
# 这是目标模型当sub到对应pub时就会执行对应的post或者get

# 继电器1
def switch_oneCallback(msg):
#  msg.data = 1
 url1= "http://"+home_ip+"/api/services/switch/turn_on"
 url2= "http://"+home_ip+"/api/services/switch/turn_off"

 headers = {
    "Authorization":token}
 data1= {"entity_id": switch1_id}
 if(msg.data >= 0 and msg.data <=5):
    response = post(url1, headers=headers, json=data1)
    rospy.loginfo("electricfan_turn_on")
 if(msg.data >= 6):
     response = post(url2, headers=headers, json=data1)
     rospy.loginfo("electricfan_turn_off")

# 继电器2
def switch_twoCallback(msg):
#  msg.data = 1
  url1= "http://"+home_ip+"/api/services/switch/turn_on"
  url2= "http://"+home_ip+"/api/services/switch/turn_off"

  headers = {
    "Authorization":token}
  data1= {"entity_id": switch2_id}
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
    words = String()
    words.data = u"灯已打开"
    vpub.publish(words)
  if(msg.data >= 6):
     response = post(url4, headers=headers, json=data2)
     rospy.loginfo("light_turn_off")
     words = String()
     words.data = u"灯已关闭"
     vpub.publish(words)









# 湿度获取
# temp = 2
def humidityCallback(msg):
 
  url6 = "http://"+ home_ip+"/api/states/"+ humidity_id
  headers = {
    "Authorization": token,
    "content-type": "application/json",
   }
  du1= rospy.Duration(0.2)
  msg1 = Float32()
  rate = rospy.Rate(1)
  value = read_numeric_state(humidity_id)
  if value is None:
    return
  msg1.data = value
  rospy.sleep(du1)      
  hpub .publish(msg1)
  rospy.loginfo("humidity:%s",msg1.data)
  words = String()
  words.data = u"当前湿度为%.1f%%" % value
  vpub.publish(words)
  rate.sleep()

  # rospy.set_param("temp",temp)


# 温度获取

def tempCallback(msg):
 
  url66 = "http://"+ home_ip+"/api/states/"+ temperature_id
  headers = {
    "Authorization": token,
    "content-type": "application/json",
   }
  du1= rospy.Duration(0.2)
  rate = rospy.Rate(1)
  msg2 =Float32()
  value = read_numeric_state(temperature_id)
  if value is None:
    return
  msg2.data = value
  rospy.sleep(du1)
  tpub .publish(msg2)
 
  words = String()
  words.data = u"当前室温为%.1f摄氏度" % value
  vpub.publish(words)
  rospy.loginfo("temperature:%s",msg2.data)
  rate.sleep()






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

  value = read_numeric_state(illuminance_id)
  if value is None:
    return
  msg3.data = int(value)
  rospy.sleep(du)        
  ipub .publish(msg3.data)

  words = String()
  words.data = u"当前光照强度为%d勒克斯" % msg3.data
  vpub.publish(words)
  rospy.loginfo("illuminance:%s",msg3.data)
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
  url6 = "http://"+home_ip+"/api/states/"+smoke_id
  headers = {
      "Authorization": token,
    "content-type": "application/json",
   }
  du = rospy.Duration(0.2)
  msg4 = Int32()
  rate = rospy.Rate(10)
  value = read_numeric_state(smoke_id)
  if value is None:
    return
  msg4.data = int(value)
  spub .publish(msg4)
  
  words = String()
  words.data = u"当前烟雾浓度为%d" % msg4.data
  vpub.publish(words)
  rospy.loginfo("smoke:%s",msg4.data)
  rate.sleep()

if __name__ == '__main__':
     rospy.init_node("home_assistant")

     home_ip = rospy.get_param("home_ip")
     token = rospy.get_param("token")
     if not token.startswith("Bearer "):
       token = "Bearer " + token
     light_id = rospy.get_param("light_id")
     switch1_id = rospy.get_param("switch1_id")
     switch2_id = rospy.get_param("switch2_id")
     temperature_id = rospy.get_param("temperature_id")
     humidity_id = rospy.get_param("humidity_id")
     illuminance_id = rospy.get_param("illuminance_id")
     curtain_id = rospy.get_param("curtain_id")
     smoke_id = rospy.get_param("smoke_id")

     rospy.Subscriber("post_switch1", Int32, switch_oneCallback)
     rospy.Subscriber("post_light", Int32,lightCallback)
     rospy.Subscriber("post_curtain", Int32,curtainCallback)
     rospy.Subscriber("post_switch2", Int32,switch_twoCallback)
     rospy.Subscriber("get_temperature", String,tempCallback)
     rospy.Subscriber("get_humidity", String,humidityCallback)
    #  rospy.Subscriber("get_door", String,ecCallback)
     rospy.Subscriber("get_illuminance", String,illuminanceCallback)
     rospy.Subscriber("get_smoke", String,smokeCallback)

    #  rospy.set_param("temp",temp)
     rospy.spin()
    
