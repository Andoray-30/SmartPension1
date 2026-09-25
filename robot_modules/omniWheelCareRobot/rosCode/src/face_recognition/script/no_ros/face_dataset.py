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


def time_delay(s):
    start_time = time.time()
    while (time.time() - start_time<s):
        xyz=0
        
cam = cv2.VideoCapture('source/save_video.mp4')
cam.set(3, 640) # set video width
cam.set(4, 480) # set video height
fps = int(round(cam.get(cv2.CAP_PROP_FPS)))
interval = 5

face_detector = cv2.CascadeClassifier('haarcascade_frontalface_default.xml')

# For each person, enter one numeric face id
face_id = input('\n enter user id end press <return> ==>  ')

print("\n [INFO] Initializing face capture. Look the camera and wait ...")

print("FPS of MP4 =%d, Interval =%dms"%(fps,1000/interval))

frame_cnt = 0

# Initialize individual sampling face count
count = 0

while(True):

    ret, img = cam.read()
    if ret == False:
        break
    elif count >= 30: # Take 30 face sample and stop video
        break
    img = cv2.flip(img, 1) # flip video image vertically
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    faces = face_detector.detectMultiScale(gray, 1.3, 5)
    
    frame_cnt += 1
    if frame_cnt % (int(fps/interval)) == 0:
        for (x,y,w,h) in faces:

            cv2.rectangle(img, (x,y), (x+w,y+h), (255,0,0), 2)     
            count += 1

            # Save the captured image into the datasets folder
            cv2.imwrite("source/dataset/User." + str(face_id) + '.' + str(count) + ".jpg", gray[y:y+h,x:x+w])

            # cv2.imshow('image', img)
    

# Do a bit of cleanup
print("\n [INFO] Exiting Program and cleanup stuff")
cam.release()
cv2.destroyAllWindows()


