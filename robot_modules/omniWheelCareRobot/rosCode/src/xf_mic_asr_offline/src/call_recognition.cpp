// 语音录音调度：原模式保留唤醒门槛；创新模式连续监听，播报时暂停。
#include <ros/ros.h>
#include <std_msgs/String.h>
#include <std_msgs/Int8.h>
#include <std_msgs/Bool.h>
#include <xf_mic_asr_offline/Get_Offline_Result_srv.h>
#include <mutex>
#include <string>

namespace {
std::mutex state_mutex;
bool awake = false, innovation = false, innovation_listening = false, speaking = false;
double ready_at = 0.0, wake_delay = 1.0, speech_gap = 0.25;

double now() { return ros::WallTime::now().toSec(); }
void on_awake(const std_msgs::Int8& msg) {
    std::lock_guard<std::mutex> guard(state_mutex);
    awake = msg.data != 0;
    if (awake) ready_at = now() + wake_delay;
}
void on_mode(const std_msgs::Bool& msg) {
    std::lock_guard<std::mutex> guard(state_mutex);
    if (innovation && !msg.data) awake = false;
    innovation = msg.data;
}
void on_listening(const std_msgs::Bool& msg) {
    std::lock_guard<std::mutex> guard(state_mutex);
    innovation_listening = msg.data;
    if (innovation_listening) ready_at = now() + speech_gap;
}
void on_speaking(const std_msgs::Bool& msg) {
    std::lock_guard<std::mutex> guard(state_mutex);
    speaking = msg.data;
    if (!speaking) ready_at = now() + speech_gap;
}
}

int main(int argc, char** argv) {
    ros::init(argc, argv, "call_recognition");
    ros::NodeHandle nh;
    int confidence = 12, seconds = 20, failures = 0;
    nh.param("/confidence", confidence, 12);
    nh.param("/seconds_per_order", seconds, 20);
    nh.param("/wake_response_delay", wake_delay, 1.0);
    nh.param("/speech_resume_delay", speech_gap, 0.25);
    ros::Subscriber wake_sub = nh.subscribe("/awake_flag", 10, on_awake);
    ros::Subscriber mode_sub = nh.subscribe("/innovation/active", 10, on_mode);
    ros::Subscriber listen_sub = nh.subscribe("/innovation/listening", 10, on_listening);
    ros::Subscriber speech_sub = nh.subscribe("/voice_speaking", 20, on_speaking);
    ros::Publisher sleep_pub = nh.advertise<std_msgs::Int8>("/awake_flag", 1);
    ros::ServiceClient client = nh.serviceClient<xf_mic_asr_offline::Get_Offline_Result_srv>(
        "/xf_asr_offline_node/get_offline_recognise_result_srv");
    // 等待识别结果期间仍接收播报、停止及模式变化。
    ros::AsyncSpinner spinner(2); spinner.start();
    ros::WallRate rate(20);
    while (ros::ok()) {
        bool can_listen, continuous;
        {
            std::lock_guard<std::mutex> guard(state_mutex);
            continuous = innovation;
            can_listen = !speaking && now() >= ready_at &&
                         (innovation ? innovation_listening : awake);
        }
        if (!can_listen || !client.waitForExistence(ros::Duration(0.05))) { rate.sleep(); continue; }
        xf_mic_asr_offline::Get_Offline_Result_srv request;
        request.request.offline_recognise_start = 1;
        request.request.confidence_threshold = confidence;
        request.request.time_per_order = seconds;
        if (!client.call(request)) {
            ROS_WARN_THROTTLE(5, "[call_rec] ASR service unavailable; will retry without exiting.");
            ros::WallDuration(.3).sleep(); continue;
        }
        if (request.response.result == "ok") {
            failures = 0;
            ROS_INFO("[call_rec] recognized: %s", request.response.text.c_str());
            if (request.response.text == "小车休眠") {
                std::lock_guard<std::mutex> guard(state_mutex); awake = false;
            }
        } else if (request.response.fail_reason != "playback_deferred") {
            ++failures;
            if (!continuous && failures >= 15) {
                { std::lock_guard<std::mutex> guard(state_mutex); awake = false; }
                std_msgs::Int8 off; off.data = 0; sleep_pub.publish(off); failures = 0;
            }
        }
        rate.sleep();
    }
    return 0;
}
