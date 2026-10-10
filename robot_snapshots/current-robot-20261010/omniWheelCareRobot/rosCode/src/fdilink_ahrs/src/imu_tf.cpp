#include <ros/ros.h>
#include <sensor_msgs/Imu.h>
#include <tf/transform_broadcaster.h>
#include <string>


/* 参考ROS wiki
 * http://wiki.ros.org/tf/Tutorials/Writing%20a%20tf%20broadcaster%20%28C%2B%2B%29
 * */
double position_x ;
double position_y ;
double position_z ;

void ImuCallback(const sensor_msgs::ImuConstPtr& imu_data) {
    static tf::TransformBroadcaster br;//广播器
    tf::Transform transform;
    transform.setOrigin(tf::Vector3(position_x, position_y, position_z));//设置平移部分
    // printf("%2f,%2f,%2f",position_x, position_y, position_z);
      //ROS_INFO(position_x, position_y, position_z);
    //从IMU消息包中获取四元数数据
    tf::Quaternion q;
    q.setX(imu_data->orientation.x);
    q.setY(imu_data->orientation.y);
    q.setZ((imu_data->orientation.z));
    q.setW((imu_data->orientation.w));

    // tf::Quaternion quat;
    // geometry_msgs::Quaternion qua;
    // tf::quaternionMsgToTF(imu_data->orientation, quat);
    // double roll, pitch, yaw;//定义存储r\p\y的容器
    // tf::Matrix3x3(quat).getRPY(roll, pitch, yaw);//进行转换
    // qua = tf::createQuaternionMsgFromRollPitchYaw(roll, pitch, yaw-2.356);
    // quat.setX(qua.x);
    // quat.setY(qua.y);
    // quat.setZ(qua.z);
    // quat.setW(qua.w);
    // quat.normalized();//归一化
    // transform.setRotation(quat);//设置旋转部分
     q.normalized();//归一化
     transform.setRotation(q);//设置旋转部分

    //transform.setRotation(q);//设置旋转部分
    //广播出去
   // br.sendTransform(tf::StampedTransform(transform, ros::Time::now(), "wolrd", "imu"));
}
int main (int argc, char ** argv) {
    ros::init(argc, argv, "imu_data_to_tf");
    
    
    ros::NodeHandle node;

    std::string imu_topic;
    
    node.param("/imu_tf/imu_topic", imu_topic, std::string("/imu"));
    node.param("/imu_tf/position_x", position_x, 0.0);
    node.param("/imu_tf/position_y", position_y, 0.0);
    node.param("/imu_tf/position_z", position_z, 0.0);
    
    ros::Subscriber sub = node.subscribe(imu_topic.c_str(), 10, &ImuCallback);

    ros::spin();
    return 0;
}
