#!/usr/bin/env python
# coding=utf-8
#EPRobot 


'''
Haar Cascade Face detection with OpenCV  
    Based on tutorial by pythonprogramming.net
    Visit original post: https://pythonprogramming.net/haar-cascade-face-eye-detection-python-opencv-tutorial/  
Adapted by Marcelo Rovai - MJRoBot.org @ 7Feb2018 
'''

import numpy as np
import cv2

fourcc = cv2.VideoWriter_fourcc(*'mp4v') #   *'mp4v' *'XVID'  
out_cat = cv2.VideoWriter("source/face_detect.mp4", fourcc, 20.0, (640, 480), True) 

# multiple cascades: https://github.com/Itseez/opencv/tree/master/data/haarcascades
faceCascade = cv2.CascadeClassifier('haarcascade_frontalface_default.xml')

cap = cv2.VideoCapture('source/save_video.mp4')
cap.set(3,640) # set Width
cap.set(4,480) # set Height

while True:
    ret, img = cap.read()
    if ret is not True:
        print('detect over!')
        break
    img = cv2.flip(img, 1)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    
    
    # gray 表示输入 grayscale 图像
    # scaleFactor 表示每个图像缩减的比例大小
    # minNeighbors 表示每个备选矩形框具备的邻近数量。数字越大，假正类越少
    # minSize 表示人脸识别的最小矩形大小
    faces = faceCascade.detectMultiScale(
        gray,
        scaleFactor=1.2,
        minNeighbors=5,     
        minSize=(20, 20)
    )

    for (x,y,w,h) in faces:
        cv2.rectangle(img,(x,y),(x+w,y+h),(255,0,0),2)
        roi_gray = gray[y:y+h, x:x+w]
        roi_color = img[y:y+h, x:x+w]
        
    if faces.any():
        cv2.imwrite("source/detect_face_pic.jpg", img)
        print('detect face succeed!')
        break
    
    k = cv2.waitKey(30) & 0xff
    if k == 27: # press 'ESC' to quit
        print('detect quit!')
        break


cap.release()
cv2.destroyAllWindows()
