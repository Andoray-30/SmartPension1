#!/usr/bin/env python
# coding=utf-8
#EPRobot 


''''
Capture multiple Faces from multiple users to be stored on a DataBase (dataset directory)
	==> Faces will be stored on a directory: dataset/ (if does not exist, pls create one)
	==> Each face will have a unique numeric integer ID as 1, 2, 3, etc                       

Based on original code by Anirban Kar: https://github.com/thecodacus/Face-Recognition    

Developed by Marcelo Rovai - MJRoBot.org @ 21Feb18    

'''

import os
import time
import cv2, cv_bridge
import rospy
import random
import numpy as np
from enum import Enum
#from detectColor import detectColor
from sensor_msgs.msg import CompressedImage
from sensor_msgs.msg import Image
#import matplotlib.pyplot as plt
#import matplotlib.image as mpimg





class FACE_DATASET:

    def time_delay(self,s):
        start_time = time.time()
        while (time.time() - start_time<s):
            xyz=0


    def __init__(self):
    
        # Initialize individual sampling face count    
        self.sample_face_max = rospy.get_param('~sample_face_max', 50)
        
        self.face_id = rospy.get_param('~face_id', '6')

        self.interval = rospy.get_param('~time_interval', 0.3)

        self.face_detector = cv2.CascadeClassifier('haarcascade_frontalface_default.xml')

        # For each person, enter one numeric face id
        # self.face_id = input('\n enter face id end press <return> ==>  ')

        print("\n [INFO] Initializing face capture. Look the camera and wait ...")
        
        self.bridge = cv_bridge.CvBridge()
        self.image_sub = rospy.Subscriber('/camera/rgb/image_raw', Image, self.image_callback, queue_size=20)
        self.image_pub = rospy.Publisher('/image_face', Image, queue_size=10)
        self.image_pub_compressed = rospy.Publisher('/image_face/compressed', CompressedImage, queue_size=10)

        self.count = 0
        
        self.get_face_time_last = time.time()

    def image_callback(self, msg):
        image = self.bridge.imgmsg_to_cv2(msg,desired_encoding='bgr8')
        #image = self.bridge.compressed_imgmsg_to_cv2(msg, desired_encoding="passthrough")
        
        (height, width) = image.shape[:2] 
        
        if height<480 and width<640:
            return
        #print("Finding face...")
        if self.count >= self.sample_face_max:
            print("Face id: %s sample over!"%(self.face_id))
            os._exit(0)
        if time.time() - self.get_face_time_last > self.interval:
            self.get_face_time_last = time.time()
            image = cv2.flip(image, 1) # flip video image vertically
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            
            faces = self.face_detector.detectMultiScale(gray, 1.3, 5)
            
            for (x,y,w,h) in faces:

                cv2.rectangle(image, (x,y), (x+w,y+h), (255,0,0), 2)     
                self.count += 1
                print("Find Face! id:%s Cnt:%d"%(self.face_id,self.count))
                # Save the captured image into the datasets folder
                cv2.imwrite("source/dataset/User." + str(self.face_id) + '.' + str(self.count) + ".jpg", gray[y:y+h,x:x+w])
                gray_img = self.bridge.cv2_to_compressed_imgmsg(gray[y:y+h,x:x+w])
                self.image_pub_compressed.publish(gray_img)

#main function
if __name__=="__main__":
    try:
        rospy.init_node('face_dataset_node',anonymous=True)
        rospy.loginfo('face dataset start...')
        
        facedataset = FACE_DATASET()
        rospy.spin()
    except KeyboardInterrupt:
        #cam.release()
        print("\n [INFO] Exiting Program and cleanup stuff")



