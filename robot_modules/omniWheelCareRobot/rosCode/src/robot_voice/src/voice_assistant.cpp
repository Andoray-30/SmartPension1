/*
 * 语音合成（Text To Speech，TTS）技术能够自动将任意文字实时转换为连续的
 * 自然语音，是一种能够在任何时间、任何地点，向任何人提供语音信息服务的
 * 高效便捷手段，非常符合信息时代海量数据、动态更新和个性化查询的需求。
 */

#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <unistd.h>
#include <signal.h>
#include <sys/wait.h>
#include <mutex>
#include <condition_variable>
#include <deque>
#include <utility>
#include <thread>
#include <algorithm>
#include <cerrno>
#include <chrono>
#include <std_msgs/Int8.h>

#include "robot_voice/qtts.h"
#include "robot_voice/msp_cmn.h"
#include "robot_voice/msp_errors.h"

#include "ros/ros.h"
#include "std_msgs/String.h"
#include "std_msgs/Bool.h"
#include<std_msgs/Int32.h>
#include <std_msgs/Float32.h>
/* wav音频头部格式 */

// int t = ros::param::get("temp111",t);
typedef struct _wave_pcm_hdr
{
	char            riff[4];                // = "RIFF"
	int		size_8;                 // = FileSize - 8
	char            wave[4];                // = "WAVE"
	char            fmt[4];                 // = "fmt "
	int		fmt_size;		// = 下一个结构体的大小 : 16
	
	short int       format_tag;             // = PCM : 1
	short int       channels;               // = 通道数 : 1
	int		samples_per_sec;        // = 采样率 : 8000 | 6000 | 11025 | 16000
	int		avg_bytes_per_sec;      // = 每秒字节数 : samples_per_sec * bits_per_sample / 8
	short int       block_align;            // = 每采样点字节数 : wBitsPerSample / 8
	short int       bits_per_sample;        // = 量化比特数: 8 | 16
	
	char            data[4];                // = "data";
	int		data_size;              // = 纯数据长度 : FileSize - 44 
} wave_pcm_hdr;

/* 默认wav音频头部数据 */
wave_pcm_hdr default_wav_hdr = 
{
{ 'R', 'I', 'F', 'F' },
	0,
{'W', 'A', 'V', 'E'},
{'f', 'm', 't', ' '},
	16,
	1,
	1,
	16000,
	32000,
	2,
	16,
{'d', 'a', 't', 'a'},
	0  
};
/* 文本合成 */
int text_to_speech(const char* src_text, const char* des_path, const char* params)
{
	int          ret          = -1;
	FILE*        fp           = NULL;
	const char*  sessionID    = NULL;
	unsigned int audio_len    = 0;
	wave_pcm_hdr wav_hdr      = default_wav_hdr;
	int          synth_status = MSP_TTS_FLAG_STILL_HAVE_DATA;
	
	if (NULL == src_text || NULL == des_path)
	{
		printf("params is error!\n");
		return ret;
	}
	fp = fopen(des_path, "wb");
	if (NULL == fp)
	{
		printf("open %s error.\n", des_path);
		return ret;
	}
	/* 开始合成 */
	sessionID = QTTSSessionBegin(params, &ret);
	if (MSP_SUCCESS != ret)
	{
		printf("QTTSSessionBegin failed, error code: %d.\n", ret);
		fclose(fp);
		return ret;
	}
	ret = QTTSTextPut(sessionID, src_text, (unsigned int)strlen(src_text), NULL);
	if (MSP_SUCCESS != ret)
	{
		printf("QTTSTextPut failed, error code: %d.\n",ret);
		QTTSSessionEnd(sessionID, "TextPutError");
		fclose(fp);
		return ret;
	}
	printf("正在合成 ...\n");
	fwrite(&wav_hdr, sizeof(wav_hdr) ,1, fp); //添加wav音频头，使用采样率为16000
	while (1) 
	{
		/* 获取合成音频 */
		const void* data = QTTSAudioGet(sessionID, &audio_len, &synth_status, &ret);
		if (MSP_SUCCESS != ret)
			break;
		if (NULL != data)
		{
			fwrite(data, audio_len, 1, fp);
			wav_hdr.data_size += audio_len; //计算data_size大小
		}
		if (MSP_TTS_FLAG_DATA_END == synth_status)
			break;
		printf(">");
		usleep(150*1000); //防止频繁占用CPU
	}
	printf("\n");
	if (MSP_SUCCESS != ret)
	{
		printf("QTTSAudioGet failed, error code: %d.\n",ret);
		QTTSSessionEnd(sessionID, "AudioGetError");
		fclose(fp);
		return ret;
	}
	/* 修正wav文件头数据的大小 */
	wav_hdr.size_8 += wav_hdr.data_size + (sizeof(wav_hdr) - 8);
	
	/* 将修正过的数据写回文件头部,音频文件为wav格式 */
	fseek(fp, 4, 0);
	fwrite(&wav_hdr.size_8,sizeof(wav_hdr.size_8), 1, fp); //写入size_8的值
	fseek(fp, 40, 0); //将文件指针偏移到存储data_size值的位置
	fwrite(&wav_hdr.data_size,sizeof(wav_hdr.data_size), 1, fp); //写入data_size的值
	fclose(fp);
	fp = NULL;
	/* 合成完毕 */
	ret = QTTSSessionEnd(sessionID, "Normal");
	if (MSP_SUCCESS != ret)
	{
		printf("QTTSSessionEnd failed, error code: %d.\n",ret);
	}
	
	return ret;
}

std::string to_string(int val) 
{
	char buf[20];
	sprintf(buf, "%d", val);
	return std::string(buf);
}



int temp=26;
int temp1;
int  temp2;
int humi=19 , humi1 , humi2;
int illu=119;
ros::Publisher voice_speaking_pub;
ros::Publisher acknowledgement_done_pub;
ros::Publisher wake_response_active_pub;
// temp1 = temp / 10;
// temp2 = temp %10;
void getTCallback(std_msgs::Float32 getT)
{
	temp = getT.data;
	// 对其进行处理数字拆分
	// temp1 = temp / 10;
	// temp2 = temp %10;
}

void getHCallback(std_msgs::Float32 getH)
{
	humi = getH.data;
	// humi1 = humi / 10;
	// humi2 = humi %10;
}

void getICallback(std_msgs::Int32 getI)
{
	illu = getI.data;
}



std::string shell_quote(const std::string& value)
{
    std::string quoted("'");
    for (std::string::const_iterator it = value.begin(); it != value.end(); ++it)
    {
        if (*it == '\'')
            quoted += "'\\''";
        else
            quoted += *it;
    }
    return quoted + "'";
}

// 单个播放线程；唤醒优先，终止整个播放进程组，避免两个声源叠加。
std::mutex audio_mutex;
std::condition_variable audio_changed;
std::deque<std::string> audio_queue;
std::deque<std::pair<std::string, std::string> > acknowledgement_queue;
bool audio_stopping = false, wake_pending = false;
pid_t audio_child = -1;
unsigned long audio_revision = 0;
double normal_gain = 0.7, response_gain = 0.7;
bool audio_dry_run = false;

void wake_response(const std_msgs::Int8& msg)
{
    if (!msg.data) return;
    std::lock_guard<std::mutex> guard(audio_mutex);
    ++audio_revision;
    audio_queue.clear();
    acknowledgement_queue.clear();
    wake_pending = true;
    if (audio_child > 0) kill(-audio_child, SIGTERM);
    audio_changed.notify_all();
}

void command_acknowledgement(const std_msgs::String& msg)
{
    const std::size_t separator = msg.data.find('\t');
    if (separator == std::string::npos || separator == 0) return;
    std::lock_guard<std::mutex> guard(audio_mutex);
    if (acknowledgement_queue.size() >= 5) return;
    acknowledgement_queue.push_back(std::make_pair(msg.data.substr(0, separator), msg.data.substr(separator+1)));
    audio_changed.notify_all();
}

void audio_worker()
{
    while (true) {
        std::unique_lock<std::mutex> lock(audio_mutex);
        audio_changed.wait(lock, [] { return audio_stopping || wake_pending || !acknowledgement_queue.empty() || !audio_queue.empty(); });
        if (audio_stopping) break;
        const bool response = wake_pending;
        const bool acknowledgement = !response && !acknowledgement_queue.empty();
        std::string ack_id;
        std::string text;
        if (response) { text = "我在"; wake_pending = false; }
        else if (acknowledgement) {
            ack_id = acknowledgement_queue.front().first;
            text = acknowledgement_queue.front().second;
            acknowledgement_queue.pop_front();
        } else { text = audio_queue.front(); audio_queue.pop_front(); }
        unsigned long revision = audio_revision;
        std::string gain = std::to_string((response || acknowledgement) ? response_gain : normal_gain);
        if (response) { std_msgs::Bool active; active.data = true; wake_response_active_pub.publish(active); }
        std_msgs::Bool state; state.data = true; voice_speaking_pub.publish(state);
        if (audio_dry_run) {
            ROS_INFO("[audio-test] %s gain=%s", text.c_str(), gain.c_str());
            audio_changed.wait_for(lock, std::chrono::milliseconds(response ? 100 : 1500),
                                   [revision] { return audio_stopping || audio_revision != revision; });
        } else {
            // fork 后只调用异步信号安全函数，不在多线程子进程中运行 shell。
            pid_t pid = fork();
            if (pid == 0) {
                setpgid(0, 0);
                execl("/home/ub/anaconda3/bin/python", "python",
                      "/home/ub/omniWheelCareRobot/rosCode/src/robot_voice/scripts_female_tts.py",
                      "--gain", gain.c_str(), "--", text.c_str(), (char*)NULL);
                _exit(127);
            }
            audio_child = pid;
            if (pid > 0) setpgid(pid, pid);
            lock.unlock();
            int status = 0;
            if (pid > 0) {
                while (waitpid(pid, &status, 0) < 0 && errno == EINTR) {}
            }
            lock.lock();
            audio_child = -1;
            if (pid < 0 || (revision == audio_revision && !audio_stopping && status != 0))
                ROS_WARN("Speech playback failed or unavailable; status=%d", status);
        }
        // 被唤醒打断时保持静音门槛，直到紧接着的“我在”播完。
        if (!wake_pending) { state.data = false; voice_speaking_pub.publish(state); }
        if (response) { std_msgs::Bool active; active.data = false; wake_response_active_pub.publish(active); }
        if (acknowledgement && revision == audio_revision && !audio_stopping) {
            std_msgs::String done; done.data = ack_id; acknowledgement_done_pub.publish(done);
            ROS_INFO("[voice-ack] completed id=%s", ack_id.c_str());
        }
    }
    std_msgs::Bool state; state.data = false; voice_speaking_pub.publish(state);
    wake_response_active_pub.publish(state);
}

void stop_audio()
{
    std::lock_guard<std::mutex> guard(audio_mutex);
    audio_stopping = true;
    if (audio_child > 0) kill(-audio_child, SIGTERM);
    audio_changed.notify_all();
}

void voiceWordsCallback(const std_msgs::String::ConstPtr& msg)
{
	char cmd[2000];
	const char* text;
	int co2= 867;
	temp1 = temp / 10;
	temp2 = temp %10;
	humi1 = humi / 10;
	humi2 = humi %10;
	
	int         ret                  = MSP_SUCCESS;
	const char* session_begin_params = "engine_type = local,voice_name=xiaoyan, text_encoding = UTF8, tts_res_path = fo|/home/ub/omniWheelCareRobot/rosCode/src/robot_voice/config/msc/res/tts/xiaoyan.jet;fo|/home/ub/omniWheelCareRobot/rosCode/src/robot_voice/config/msc/res/tts/common.jet, sample_rate = 16000, speed = 50, volume = 60, pitch = 50, rdn = 2";
	// const char* session_begin_params = "voice_name = xiaoyan, text_encoding = utf8, sample_rate = 16000, speed = 50, volume = 50, pitch = 50, rdn = 2";
	const char* filename             = "tts_sample.wav"; //合成的语音文件名称
	std::cout<<"I heard :"<<msg->data.c_str()<<std::endl;
	
	std::string dataString = msg->data;
	if(dataString == "温度" 
		|| dataString == "现在温度")
	{
		
		dataString = "当前温度为" + to_string(temp1)+"十"+ to_string(temp2) + "摄氏度，当前湿度为百分之" + to_string(humi1)+"十" +to_string(humi2);
		text =  dataString.c_str();
		std::cout<<text<<std::endl;
	}
	
	else if(dataString == "光照强度" 
		|| dataString == "光强")
	{
		dataString = "当前光照强度为"+ to_string(illu) +"勒克斯，开灯,开窗帘" ;
		text =dataString.c_str();
		std::cout<<text<<std::endl;
	}
	
	
	else if(dataString == "烟雾浓度" 
		|| dataString == "烟雾")
	{
		dataString = "当前未检测到烟雾，二氧化碳浓度为"+ to_string(co2) +"ppm，打开电磁阀" ;
		
		text = dataString.c_str() ;
		std::cout<<text<<std::endl;
	}
	    else if(dataString.find("时间") != std::string::npos)
    {
        //获取当前时间
        struct tm *ptm; 
        long ts; 

        ts = time(NULL); 
        ptm = localtime(&ts); 
        std::string string = "现在时间" + to_string(ptm-> tm_hour) + "点" + to_string(ptm-> tm_min) + "分";

        char timeString[40] = {0};
        string.copy(timeString, sizeof(string), 0);
        text = timeString;
        std::cout<<text<<std::endl;
    }
	else
	{
		text = msg->data.c_str();
	}
	
	/* Use the system local speech engine. The bundled iFLYTEK offline
	 * TTS trial is expired and returns 11212, so it cannot synthesize audio. */
	std::string spoken(text ? text : "");
	printf("local speech: %s\n", spoken.c_str());
	std::lock_guard<std::mutex> guard(audio_mutex);
	// 有限队列，唤醒时会清除尚未播放的旧巡检内容。
	if (audio_queue.size() < 5) audio_queue.push_back(spoken);
	audio_changed.notify_all();
}

void toExit()
{
	printf("按任意键退出 ...\n");
	getchar();
	MSPLogout(); //退出登录
}

int main(int argc, char* argv[])
{
	int         ret                  = MSP_SUCCESS;
	const char* login_params         = "appid = f03b47f2, work_dir = .";//登录参数,appid与msc库绑定,请勿随意改动
	/*
	 * rdn:           合成音频数字发音方式
	 * volume:        合成音频的音量
	 * pitch:         合成音频的音调
	 * speed:         合成音频对应的语速
	 * voice_name:    合成发音人
	 * sample_rate:   合成音频采样率
	 * text_encoding: 合成文本编码格式
	 *
	 */
	//const char* session_begin_params = "voice_name = xiaoyan, text_encoding = utf8, sample_rate = 16000, speed = 50, volume = 50, pitch = 50, rdn = 2";
	//const char* filename             = "tts_sample.wav"; //合成的语音文件名称
	//const char* text                 = "亲爱的用户，您好，这是一个语音合成示例，感谢您对科大讯飞语音技术的支持！科大讯飞是亚太地区最大的语音上市公司，股票代码：002230"; //合成文本
	
	/* 用户登录 */
	ret = MSPLogin(NULL, NULL, login_params);//第一个参数是用户名，第二个参数是密码，第三个参数是登录参数，用户名和密码可在http://www.xfyun.cn注册获取
	if (MSP_SUCCESS != ret)
	{
		printf("MSPLogin failed, error code: %d.\n", ret);
		//goto exit ;//登录失败，退出登录
		toExit();
	}
	printf("\n###########################################################################\n");
	printf("## 语音合成（Text To Speech，TTS）技术能够自动将任意文字实时转换为连续的 ##\n");
	printf("## 自然语音，是一种能够在任何时间、任何地点，向任何人提供语音信息服务的  ##\n");
	printf("## 高效便捷手段，非常符合信息时代海量数据、动态更新和个性化查询的需求。  ##\n");
	printf("###########################################################################\n\n");
	
	ros::init(argc,argv,"VoiceAssistant");
	ros::NodeHandle n;
	ros::NodeHandle private_n("~");
	private_n.param("normal_gain", normal_gain, 0.7);
	private_n.param("response_gain", response_gain, 0.7);
	private_n.param("audio_dry_run", audio_dry_run, false);
	normal_gain = std::max(0.0, std::min(1.0, normal_gain));
	response_gain = std::max(0.0, std::min(1.0, response_gain));
	voice_speaking_pub = n.advertise<std_msgs::Bool>("voice_speaking", 20, true);
	acknowledgement_done_pub = n.advertise<std_msgs::String>("/voice_command/ack_done", 10);
	wake_response_active_pub = n.advertise<std_msgs::Bool>("/voice_response/active", 10, true);
	std_msgs::Bool initial_response; initial_response.data = false; wake_response_active_pub.publish(initial_response);
	std_msgs::Bool initial_speaking;
	initial_speaking.data = false;
	voice_speaking_pub.publish(initial_speaking);
	ros::Subscriber wake_sub = n.subscribe("/awake_flag", 10, wake_response);
	ros::Subscriber ack_sub = n.subscribe("/voice_command/ack", 10, command_acknowledgement);
	std::thread playback(audio_worker);
	
	ros::Subscriber sub =n.subscribe("voiceWords", 1000, voiceWordsCallback);
	ros::Subscriber subH =n.subscribe("getHumidity", 1000, getHCallback);
	ros::Subscriber subT =n.subscribe("getTemperature", 100, getTCallback);
	ros::Subscriber subI =n.subscribe("getIlluminance", 100, getICallback);
	ros::spin();
	stop_audio();
	playback.join();
	exit:
	printf("按任意键退出 ...\n");
	getchar();
	MSPLogout(); //退出登录
	
	return 0;
}

