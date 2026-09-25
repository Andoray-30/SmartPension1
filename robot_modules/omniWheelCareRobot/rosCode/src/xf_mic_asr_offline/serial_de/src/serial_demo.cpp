#include <ros/ros.h>
#include <serial/serial.h>
#include <iostream>
#include <std_msgs/String.h>
#include <std_msgs/Int8.h>

ros::Publisher cmd_vel_pub;
int main(int argc, char** argv)
{
    setlocale(LC_ALL,"");
    ros::init(argc, argv, "serial_port");
    //创建句柄（虽然后面没用到这个句柄，但如果不创建，运行时进程会出错）
    ros::NodeHandle n;
    std::string api;
    int rate,shi,ge;
    cmd_vel_pub = n.advertise<std_msgs::Int8>("cmd_flag", 10);
    //创建一个serial对象
    serial::Serial sp;
    //创建timeout
    serial::Timeout to = serial::Timeout::simpleTimeout(100);
   if (n.getParam("param_api", api) && n.getParam("param_rate", rate) )
     {
       ROS_INFO_STREAM("sucessfully accept api,rate");
      }
     else
      {
       ROS_ERROR_STREAM("failed to accept api,rate ");
       }
    //设置要打开的串口名称
    sp.setPort(api);
    //设置串口通信的波特率
    sp.setBaudrate(rate);
    //串口设置timeout
    sp.setTimeout(to);

    try
    {
        //打开串口
        sp.open();
    }
    catch(serial::IOException& e)
    {
        ROS_ERROR_STREAM("Unable to open port.");
        return -1;
    }
    
    //判断串口是否打开成功
    if(sp.isOpen())
    {
       
        ROS_INFO_STREAM("/dev/ttyUSB0 is opened.");
    }
    else
    {
        ROS_INFO_STREAM("/dev/ttyUSB0 opened failedly.");
        return -1;
    }
    
    ros::Rate loop_rate(500);
    while(ros::ok())
    {
        //获取缓冲区内的字节数
        size_t n = sp.available();
        if(n!=0)
        {
            uint8_t buffer[1024];
            //读出数据
            n = sp.read(buffer, n);
            for(int i=0; i<n; i++)
            {
                //16进制的方式打印到屏幕
                std::cout << std::hex << (buffer[i] & 0xff) << " ";
                std_msgs::Int8 head;
                head.data = buffer[0];
                std_msgs::Int8 tail;
                tail.data = buffer[5];
                std_msgs::Int8 flag;
                
                if(head.data == 90 && buffer[1] == 6 && tail.data == 22)
                {
                    flag.data=buffer[3];
                    cmd_vel_pub.publish(flag);
                }
            }
            std::cout << std::endl;
            //把数据发送回去
            sp.write(buffer, n);

            ros::Time end = ros::Time::now();
            ROS_INFO("当前时间戳为:%.2f",end.toSec());
            time_t now; //实例化time_t结构    
            struct tm *timenow; //实例化tm结构指针    
            time(&now);     //time函数读取现在的时间(国际标准时间非北京时间)，然后传值给now    
            timenow = localtime(&now);   //localtime函数把从time取得的时间now换算成你电脑中的时间(就是你设置的地区)    
            printf("Local time is: %s",asctime(timenow));
            //把数据发送回去 
        }
         loop_rate.sleep();
    }
    //关闭串口
    sp.close();
 
    return 0;
}


