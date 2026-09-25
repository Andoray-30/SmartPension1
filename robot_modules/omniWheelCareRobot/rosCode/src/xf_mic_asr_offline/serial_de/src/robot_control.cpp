#include <ros/ros.h>
#include <std_msgs/String.h>
#include <std_msgs/Int8.h>
#include <geometry_msgs/Twist.h>
#include <geometry_msgs/PoseStamped.h>

geometry_msgs::Twist cmd_msg;
ros::Publisher robot_cmd_pub;
void cmd_control(const std_msgs::Int8::ConstPtr& msg)
{
    int num=msg->data;
    ROS_INFO("receive the cmd_flag successfully");
    if(num==0)
    {
      		cmd_msg.linear.x = 0.4;
                cmd_msg.linear.y = 0;
        	cmd_msg.angular.z = 0;
                robot_cmd_pub.publish(cmd_msg);
                //ROS_INFO("num=0,go straight");
     }
    else if(num==1)
    {
      		cmd_msg.linear.x = 0.3;
                cmd_msg.linear.y = 0;
                cmd_msg.angular.z = 0.5;
                robot_cmd_pub.publish(cmd_msg);
                ROS_INFO("num=1,turn left");
     }
    else if(num==2)
    {
      		cmd_msg.linear.x = 0.3;
                cmd_msg.linear.y = 0;
        	cmd_msg.angular.z = -0.5;
                robot_cmd_pub.publish(cmd_msg);
                ROS_INFO("num=2,turn right");
     }
    else if(num==3)
    {
      		cmd_msg.linear.x = 0;
                cmd_msg.linear.y = 0;
        	cmd_msg.angular.z = 0;
                robot_cmd_pub.publish(cmd_msg);
                ROS_INFO("num=3,stop!");
     }
}


int main(int argc, char  *argv[])
{
   // setlocale(LC_ALL,"");
    
    ros::init(argc,argv,"listener");
    
    ros::NodeHandle nh;

    robot_cmd_pub = nh.advertise<geometry_msgs::Twist>("robot_cmd_vel", 10);
    ros::Subscriber cmd_sub = nh.subscribe("cmd_flag",10,cmd_control);
    
    ros::spin();//循环读取接收的数据，并调用回调函数处理

    return 0;
}
