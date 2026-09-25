#!/usr/bin/env python
# coding=utf-8
#EPRobot 

''''
Real Time Face Recogition
	==> Each face stored on dataset/ dir, should have a unique numeric integer ID as 1, 2, 3, etc                       
	==> LBPH computed model (trained faces) should be on trainer/ dir
Based on original code by Anirban Kar: https://github.com/thecodacus/Face-Recognition    

Developed by Marcelo Rovai - MJRoBot.org @ 21Feb18  

'''

import cv2, cv_bridge
import numpy as np
import os 
import time
import rospy
import random
import numpy as np
from enum import Enum
#from detectColor import detectColor
from sensor_msgs.msg import CompressedImage
from sensor_msgs.msg import Image
from std_msgs.msg import Int16MultiArray


#fourcc = cv2.VideoWriter_fourcc(*'mp4v') #   *'mp4v' *'XVID'  
#out_cat = cv2.VideoWriter("save_video_detect.mp4", fourcc, 20.0, (640, 480), True) 


recognizer = cv2.face.createLBPHFaceRecognizer()
# recognizer = cv2.face.LBPHFaceRecognizer_create()
recognizer.load('source/trainer/trainer.yml')
# recognizer.read('source/trainer/trainer.yml')
cascadePath = "haarcascade_frontalface_default.xml"
faceCascade = cv2.CascadeClassifier(cascadePath);

font = cv2.FONT_HERSHEY_SIMPLEX

#iniciate id counter
id = 0

# names related to ids: example ==> Marcelo: id=1,  etc
names = ['None','id1', 'id2','id3','id4','id5','id6'] 

class FACE_RECOGNITION:

    def time_delay(self,s):
        start_time = time.time()
        while (time.time() - start_time<s):
            xyz=0


    def __init__(self):
        self.bridge = cv_bridge.CvBridge()
        self.image_sub = rospy.Subscriber('/camera/rgb/image_raw', Image, self.image_callback, queue_size=20)
        self.image_pub = rospy.Publisher('/image_face', Image, queue_size=10)
        self.image_pub_compressed = rospy.Publisher('/image_face/compressed', CompressedImage, queue_size=10)
        self.face_rst_pub=rospy.Publisher('/face_rst',Int16MultiArray,queue_size = 20)

        self.valid_count = 0
        self.invalid_count = 0
        
        self.get_face_time_last = time.time()

    def image_callback(self, msg):
        image = self.bridge.imgmsg_to_cv2(msg,desired_encoding='bgr8')
        #image = self.bridge.compressed_imgmsg_to_cv2(msg, desired_encoding="passthrough")
        
        (height, width) = image.shape[:2] 
        
        if height>=480 and width>=640:
            minW = 0.1*width
            minH = 0.1*height        
            image = cv2.flip(image, 1) # Flip vertically
            gray = cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)

            faces = faceCascade.detectMultiScale( 
                gray,
                scaleFactor = 1.2,
                minNeighbors = 5,
                minSize = (int(minW), int(minH)),
               )
            self.valid_count = 0
            self.invalid_count = 0
            
            face_msg = Int16MultiArray()
            face_msg.data = [0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0]
            face_msg.data[0] = len(faces)
            for(x,y,w,h) in faces:

                cv2.rectangle(image, (x,y), (x+w,y+h), (0,255,0), 2)

                id, confidence = recognizer.predict(gray[y:y+h,x:x+w])

                # Check if confidence is less them 100 ==> "0" is perfect match 
                if (confidence < 100):
                    self.valid_count += 1
                    face_msg.data[(self.valid_count+self.invalid_count)*2-1] = id
                    face_msg.data[(self.valid_count+self.invalid_count)*2] = 100-confidence
                    id = names[id]
                    confidence = "  {0}%".format(round(100 - confidence))
                else:
                    self.invalid_count += 1
                    face_msg.data[(self.valid_count+self.invalid_count)*2-1] = 255
                    face_msg.data[(self.valid_count+self.invalid_count)*2] = 100-confidence
                    id = "unknown"+str(self.invalid_count)
                    confidence = "  {0}%".format(round(100 - confidence))
                
                cv2.putText(image, str(id), (x+5,y-5), font, 1, (255,255,255), 2)
                cv2.putText(image, str(confidence), (x+5,y+h-5), font, 1, (255,255,0), 1)  
                
                print("Detected face!Id = %s, confidence = %s" %(id,confidence))
            if self.valid_count + self.invalid_count > 0:   
                pub_img = self.bridge.cv2_to_compressed_imgmsg(image)
                self.image_pub_compressed.publish(pub_img)
                
                self.face_rst_pub.publish(face_msg)
            

#main function
if __name__=="__main__":
    try:
        rospy.init_node('face_recognition',anonymous=True)
        rospy.loginfo('face recognition start...')
        
        facerecognition = FACE_RECOGNITION()
        rospy.spin()
    except KeyboardInterrupt:
        #cam.release()
        print("\n [INFO] Exiting Program and cleanup stuff")





