# face_recognition

基于ROS的人脸识别程序，python2.7 + opencv3.2
=======
# 在EPRobot上进行基于ROS的人脸识别


### 项目所需设备

**硬件：**

EPRobot小车

Astra S双目摄像头

**语言和库：**
OpenCV 3.2
OpenCV contrib 3.2
Python 2.7

### 步骤

要创建完整的人脸识别项目，我们必须完成3个阶段：

1.人脸检测和数据收集；

2.训练识别器；

3.人脸识别。

### 第1步：部署代码到EPRobot小车

 1.将face_detectwen文件夹拷贝至小车的 **`~/robot_ws/src`** 目录下

 2.修改系统时间，终端命令如该格式：**`sudo date -s "2022-11-2 18:00"`**

 3.在终端中切换目录至 **`~/robot_ws`** ，使用 **`catkin_make`** 编译


### 第2步：测试摄像头

1.在终端执行命令：**roslaunch astra_camera astra.launch**

2.在与小车连接的虚拟机中打开rviz，查看rgb话题


### 第3步：人脸检测

人脸识别的最基础任务是「人脸检测」。你必须首先「捕捉」人脸（第 1 阶段）才能在未来与捕捉到的新人脸对比时（第 3 阶段）识别它。

最常见的人脸检测方式是使用「Haar 级联分类器」。使用基于 Haar 特征的级联分类器的目标检测是 Paul Viola 和 Michael Jones 2001 年在论文《Rapid Object Detection using a Boosted Cascade of Simple Features》中提出的一种高效目标检测方法。这种机器学习方法基于大量正面、负面图像训练级联函数，然后用于检测其他图像中的对象。这里，我们将用它进行人脸识别。最初，该算法需要大量正类图像（人脸图像）和负类图像（不带人脸的图像）来训练分类器。然后我们需要从中提取特征。好消息是 OpenCV 具备训练器和检测器。如果你想要训练自己的对象分类器，如汽车、飞机等，你可以使用 OpenCV 创建一个。

详情参见：[Cascade Classifier Training](https://docs.opencv.org/3.3.0/dc/d88/tutorial_traincascade.html)

如果不想创建自己的分类器，OpenCV 也包含很多预训练分类器，可用于人脸、眼睛、笑容等的检测。相关的 XML 文件可从该目录下载：[haarcascades](https://github.com/Itseez/opencv/tree/master/data/haarcascades)

下面，我们就开始用 OpenCV 创建人脸检测器吧！



要想深入理解面部识别，可以参考这一教程：[Haar Cascade Object Detection Face & Eye OpenCV Python Tutorial](https://pythonprogramming.net/haar-cascade-face-eye-detection-python-opencv-tutorial/)

##### 3.1 收集数据

推荐读者可以查看以下两个关于人脸识别的教程：
使用 OpenCV 和 Python 从头实现人脸识别：[superdatascience.com](https://www.superdatascience.com/opencv-face-recognition/)
理解人脸识别：[thecodacus.com](https://thecodacus.com/category/opencv/face-recognition/)

首先，第一步是创建一个简单的数据集，该数据集将储存每张人脸的 ID 和一组用于人脸检测的灰度图，我们采用EPRobot小车上的摄像头进行数据采集。但是为了数据集更加简单直接，我们需要使用现成的人脸分类器，直接从图像中截取人脸部分作为数据集。该分类器已集成在我们的功能包中。

我们也可以从 GitHub 中下载：[haarcascade_frontalface_default.xml](https://github.com/muzihuaner/Raspbian_Opencv_Python2_Facerecognition/blob/main/haarcascade_frontalface_default.xml)

接下来，在终端中依次运行以下程序：

- **roslaunch astra_camera astra.launch**（无需重复运行）
- **roslaunch face_detect face_dataset.launch**

该程序中的3个参数和含义为：
- *sample_face_max        最大采样的数量，默认30*
- *face_id                人脸序号，用于样本的分类和识别比对，每次采样均需修改*
- *time_interval          采样间隔，单位为s，默认0.3*

执行程序后，程序会自动检测相机前的人脸，并存储在「script/source/dataset」目录中。获取最大采样数量后，程序自动退出。若识别多个人脸，需要依次修改face_id并执行采样程序获取样本。

##### 3.2 训练

经过第一阶段采样后，我们需要确认数据集是否满意，若满意，即可训练 OpenCV 识别器，这一过程可由特定的 OpenCV 函数直接完成。这一步将在「script/source/trainer/」目录中保存为.yml 文件。

这一阶段操作非常简单：

1.切换目录至： **~robot_ws/src/face_detect/script**

2.执行训练脚本： **python face_training.py**

程序将抽取所有在目录「script/source/dataset/」中的照片，并返回 2 个数组：「Ids」和「faces」。通过将这些数组作为输入，我们就可以训练识别器。


在训练过后，文件「trainer.yml」将保存在我们前面定义的 trainer 目录下。此外，我们还在最后使用了 print 函数以确认已经训练的用户面部数量。

##### 3.3 识别器

这是该项目的最后阶段。这里，我们将通过摄像头捕捉一个新人脸，如果这个人的面孔之前被捕捉和训练过，我们的识别器将会返回其预测的 id 和索引，并显示识别器对其的置信度。具体操作如下：

- **roslaunch astra_camera astra.launch**（无需重复运行）
- **roslaunch face_detect face_recognition.launch**

在目录 **~robot_ws/src/face_detect/script** 中，源码 **face_recognition.py** 中定义了了一个新数组，因此我们将会展示「名称」，而不是编号的 id：

```
names = ['None', 'Marcelo', 'Paula', 'Ilza', 'Z', 'W']
```

所以，如上所示的列表，Marcelo 的 ID 或索引为 1，Paula 的 ID 等于 2。

当程序运行后，摄像头拍摄到人脸后，将会识别其 id 以及置信度，并把标签打在图像上，通过话题 **/image_face** 发布出打好标签的图片，与此同时，还会发布话题名为 **/face_rst** 的数组信息，其格式如下：

[人脸个数，id，置信度，id，置信度，id，置信度.....]

共支持同时输出10个人脸。




>>>>>>> 86b7852 (first commit)
