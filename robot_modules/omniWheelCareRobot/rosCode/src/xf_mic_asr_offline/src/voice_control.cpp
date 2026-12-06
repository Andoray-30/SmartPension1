/*******************************************************
 This contents of this file may be used by anyone
 for any reason without any conditions and may be
 used as a starting point for your own applications
 which use HIDAPI.
********************************************************/
#include <user_interface.h>
#include <recognition_text.h>
#include <recognition_audio.h>
#include <algorithm>
#include <fstream>
#include <atomic>
#include <cstring>
#include <mutex>
#include <std_msgs/Bool.h>
#include <string>
#include <locale>
#include <codecvt>
#include <ctime>
#include <ros/ros.h>
#include <std_msgs/String.h>
#include <xf_mic_asr_offline/Get_Offline_Result_srv.h>
#include <xf_mic_asr_offline/Set_Major_Mic_srv.h>
#include <xf_mic_asr_offline/Set_Led_On_srv.h>
#include <xf_mic_asr_offline/Get_Major_Mic_srv.h>
#include <xf_mic_asr_offline/Pcm_Msg.h>
#include <xf_mic_asr_offline/Start_Record_srv.h>
#include <xf_mic_asr_offline/Set_Awake_Word_srv.h>
#include <xf_mic_asr_offline/Get_Awake_Angle_srv.h>

#include <std_msgs/Int8.h>
#include <std_msgs/Int32.h>
#include <sys/stat.h>


ros::Publisher voice_words_pub;
ros::Publisher recognition_state_pub;
ros::Publisher awake_flag_pub;

ros::Publisher pub_pcm;
ros::Publisher pub_awake_angle;
ros::Subscriber sub_record_start;
ros::Subscriber sub_targrt_led_on;
ros::Subscriber sub_get_major_mic;

ros::Publisher major_mic_pub;
ros::Publisher recognise_result_pub;
std::string awake_angle_topic = "/mic/awake/angle";
std::string pcm_topic = "/mic/pcm/deno";
std::string major_mic_topic = "/mic/major_mic";

std::string voice_words = "voice_words";

std::string awake_flag = "awake_flag";

int offline_recognise_switch = 0; //离线识别默认开关
bool wake_starts_comprehensive = false;
bool external_asr = false;
std::atomic<bool> voice_output_active(false);
std::atomic<bool> innovation_mode_active(false);
std::atomic<bool> innovation_listening_active(false);
std::atomic<unsigned long> wake_generation(0);
std::atomic<bool> unified_speech_available(false);
std::mutex recognition_session_mutex;
smartpension_asr::SessionAudio audio_gate;
std::atomic<double> recognition_requested_at(0.0);

void recognition_state(const std::string& value) {
    std_msgs::String msg; msg.data = value; recognition_state_pub.publish(msg);
}

void speech_output_state(const std_msgs::Bool& msg) {
    unified_speech_available.store(true);
    voice_output_active.store(msg.data);
    if (msg.data) audio_gate.stop();
}
void innovation_mode_state(const std_msgs::Bool& msg) { innovation_mode_active.store(msg.data); }
void innovation_listening_state(const std_msgs::Bool& msg) { innovation_listening_active.store(msg.data); }
std::vector<char> pcm_buf;		  //音频流缓冲区

bool Get_request_mic_id = false;
bool Set_request_mic_id = false;
bool Set_request_led_id = false;
bool Set_request_awake_word = false;
bool Get_request_awake_angle = false;
using namespace std;

extern UserData asr_data;
extern int whether_finised ;
extern char *whole_result;
int set_led_id ;

/*获取文件大小*/
int FileSize(const char *fname)
{
	struct stat statbuf;
	if (stat(fname, &statbuf) == 0)
		return statbuf.st_size;
	return -1;
}
std::wstring s2ws(const std::string &str)
{
	using convert_typeX = std::codecvt_utf8<wchar_t>;
	std::wstring_convert<convert_typeX, wchar_t> converterX;

	return converterX.from_bytes(str);
}

std::string ws2s(const std::wstring &wstr)
{
	using convert_typeX = std::codecvt_utf8<wchar_t>;
	std::wstring_convert<convert_typeX, wchar_t> converterX;

	return converterX.to_bytes(wstr);
}

//判断是否是整数
int isnumber(char *a, int count_need)
{
	int len = strlen(a);
	if (len > count_need)
	{
		return -1;
	}
	int j = 0;
	for (int i = 0; i < len; i++)
	{
		if (a[i] <= 57 && a[i] >= 48)
		{
			j++;
		}
	}
	if (j == len)
	{
		return 0;
	}
	else
	{
		return -1;
	}
}


//字符串与字符数组拼接
char *join(std::string b, char *s2)
{
	char s1[600] = "";
	try
	{
		strcpy(s1, b.c_str());
	}
	catch (...)
	{
		cout << "[voice_control] -->>>>>join拷贝失败" << endl;
	}
	char *result = (char *)malloc(strlen(s1) + strlen(s2) + 1);
	if (result == NULL)
		exit(1);

	try
	{
		strcpy(result, s1);
		strcat(result, s2);
	}
	catch (...)
	{
		cout << "[voice_control] -->>>>>join拷贝失败" << endl;
	}
	return result;
}

//麦克风通信回调函数
int business_proc_callback(business_msg_t businessMsg)
{
	int res = 0;
	std::string deno_path = source_path + DENOISE_SOUND_PATH;
	std::string original_path = source_path + ORIGINAL_SOUND_PATH;
	char *fileName = &deno_path[0];
	char *fileName_ori = &original_path[0];
	static int index = 0;
	unsigned char buf[4096];
	//printf("business proc modId = %d, msgId = %d, size = %d", businessMsg.modId, businessMsg.msgId, businessMsg.length);
	switch (businessMsg.modId)
	{
	case 0x01:
		if (businessMsg.msgId == 0x01)
		{
			unsigned char key[] = "errcode";
			int status = whether_set_succeed(businessMsg.data, key);
			if (status == 0)
			{
				//printf(">>>>>您已开启录音\n");
			}
		}
		else if (businessMsg.msgId == 0x02)
		{
			int len = std::min<int>(PCM_MSG_LEN, businessMsg.length);
			len -= len & 1; // 单声道 16-bit PCM，丢弃不完整采样。
			if (len <= 0 || !businessMsg.data) break;
			std::vector<char> owned_pcm(len);
			char *pcm_buffer = owned_pcm.data();
#if whether_print_log
			if (pcm_buffer == NULL)
			{
				cout << "[voice_control] -- buffer is null" << endl;
			}
			else
			{
				cout << "[voice_control] -- buffer alloced successfully" << endl;
			}
			//cout << "data size:" << businessMsg.length << "len:" << len << endl;
#endif
			try
			{
				memcpy(pcm_buffer, businessMsg.data, len);
			}
			catch (...)
			{
				cout << "[voice_control] -->>>>>拷贝失败" << endl;
			}
			if (businessMsg.length < len)
			{
				len = businessMsg.length;
				cout << "[voice_control] -- businessMsg size is noenough" << endl;
			}
			if (save_pcm_local)
			{
				char *denoise_sound_path = fileName;
				if (-1 != FileSize(denoise_sound_path))
				{
					int file_size = FileSize(denoise_sound_path);
					if (file_size > max_pcm_size) //超出最大文件限制,将删除,以节省磁盘空间
					{
						remove(denoise_sound_path);
					}
				}
				get_denoised_sound(denoise_sound_path, businessMsg.data);
			}
			if (external_asr) {
				xf_mic_asr_offline::Pcm_Msg pcm_data;
				pcm_data.length = len;
				pcm_data.pcm_buf.assign(businessMsg.data, businessMsg.data + len);
				pub_pcm.publish(pcm_data);
				break;
			}
			int fed = audio_gate.feed(pcm_buffer, len, wake_generation.load(),
			                           !voice_output_active.load(),
			                           [](char* data, std::size_t size, int flag) { demo_xf_mic(data, size, flag); });
			if (fed == 1) {
				recognition_state("listening");
				ROS_INFO("[asr] first PCM ready after %.3fs", ros::WallTime::now().toSec() - recognition_requested_at.load());
			}
		}
		else if (businessMsg.msgId == 0x03)
		{
			unsigned char key[] = "errcode";
			int status = whether_set_succeed(businessMsg.data, key);
			if (status == 0)
			{
				//发布关闭前剩余的音频流
				xf_mic_asr_offline::Pcm_Msg pcm_data;
				vector<char>::iterator it;
				for (it = pcm_buf.begin(); it != pcm_buf.end(); it++)
				{
					pcm_data.pcm_buf.push_back(*it);
				}
				pcm_data.length = pcm_buf.size();
				pub_pcm.publish(pcm_data);
				pcm_buf.clear();
				//printf(">>>>>您已停止录音\n");
			}
		}
		else if (businessMsg.msgId == 0x04)
		{
			unsigned char key[] = "errcode";
			int status = whether_set_succeed(businessMsg.data, key);
			if (status == 0)
			{
				printf("[voice_control] -->>>>>开/关原始音频成功\n");
			}
		}
		else if (businessMsg.msgId == 0x05)
		{
			unsigned char key[] = "errcode";
			int status = whether_set_succeed(businessMsg.data, key);
			if (status == 0)
			{
				//printf(">>>>>设置主麦克风成功\n");
			}
		}
		else if (businessMsg.msgId == 0x06)
		{
			get_original_sound(fileName_ori, businessMsg.data);
		}
		else if (businessMsg.msgId == 0x07)
		{
			unsigned char key2[] = "beam";
			try
			{
				int major_id = whether_set_succeed(businessMsg.data, key2);
				major_mic_id = major_id;
				Get_request_mic_id = true;
				printf("[voice_control] -->>>>>主麦克风id为%d号麦克风\n", major_mic_id);
			}
			catch (...)
			{
				Get_request_mic_id = false;
			}
		}
		else if (businessMsg.msgId == 0x08)
		{
			unsigned char key[] = "errcode";
			int status = whether_set_succeed(businessMsg.data, key);
			if (status == 0)
			{
				Set_request_mic_id = true;
				//printf("\n>>>>>设置主麦克风成功\n");
			}
			else
			{
				Set_request_mic_id = false;
			}
		}
		else if (businessMsg.msgId == 0x09)
		{
			unsigned char key[] = "errcode";
			int status = whether_set_succeed(businessMsg.data, key);
			if (status == 0)
			{
				Set_request_led_id = true;
				//printf("\n>>>>>设置灯光成功\n");
			}
			else
			{
				Set_request_led_id = false;
			}
		}

		break;
	case 0x02:
		if (businessMsg.msgId == 0x01)
		{
			unsigned char key1[] = "beam";
			unsigned char key2[] = "angle";
			major_mic_id = get_awake_mic_id(businessMsg.data, key1);
			mic_angle = get_awake_mic_angle(businessMsg.data, key2);
			if (major_mic_id > 0 && major_mic_id <= 5 && mic_angle <= 360 && mic_angle >= 0)
			{
				if_awake = 1;
				led_id = get_led_based_angle(mic_angle);
				int ret1 = set_major_mic_id(major_mic_id);
				int ret2 = set_target_led_on(led_id);
				if (ret1 == 0 && ret2 == 0)
				{
					printf("[voice_control] -->>>>>第%d个麦克风被唤醒\n", major_mic_id);
					printf("[voice_control] -->>>>>唤醒角度为:%d\n", mic_angle);
					printf("[voice_control] -->>>>>已点亮%d灯\n", led_id);
					// “我在”由统一播报节点处理；新唤醒让旧录音结束并重新取句。
					wake_generation.fetch_add(1);
					audio_gate.stop();
					if (!wake_starts_comprehensive && !unified_speech_available.load())
						system("play -q -v 1.0 ~/Downloads/answer.mp3 &");
					Get_request_awake_angle = true;
					std_msgs::Int32 awake_angle;
					awake_angle.data = mic_angle;
					pub_awake_angle.publish(awake_angle);

					std_msgs::Int8 awake_flag_msg;
					// Direct-start mode goes straight to the task; do not open
					// another ASR session or talk over its team announcement.
					awake_flag_msg.data = wake_starts_comprehensive ? 0 : 1;
					awake_flag_pub.publish(awake_flag_msg);

					std_msgs::Int8 majormic;
					majormic.data = major_mic_id;
					major_mic_pub.publish(majormic);

					std_msgs::String msg;
					msg.data = "小车唤醒";
					voice_words_pub.publish(msg);
					
					whether_finised = 1;
					set_led_id = led_id;
					//printf("\n1111111111111111\n");
				}
			}
		}
		else if (businessMsg.msgId == 0x08)
		{
			unsigned char key1[] = "errstring";
			int result = whether_set_awake_word(businessMsg.data, key1);
			if (result==0)
			{
				Set_request_awake_word = true;
				//printf("\n>>>>>唤醒词设置成功\n");
			}
			else if (result==-2)
			{
				Set_request_awake_word = false;
				printf("\n[voice_control] -->>>>>唤醒词设置失败\n");

			}
		}
		
		
		break;
	case 0x03:
		if (businessMsg.msgId == 0x01)
		{
			unsigned char key[] = "status";
			int status = whether_set_succeed(businessMsg.data, key);
			char protocol_version[40]; 
			int ret = get_protocol_version(businessMsg.data,protocol_version);
			printf("[voice_control] -->>>>>麦克风%s,软件版本为:%s,协议版本为:%s\n", (status == 0 ? "正常工作" : "正在启动"),get_software_version(),protocol_version);
			if (status == 1)
			{
				char *fileName = join(source_path,SYSTEM_CONFIG_PATH);
				send_resource_info(fileName, 0);
			}
			else
			{
				is_boot = 1;
			}
		}

		break;

	case 0x04:
		if (businessMsg.msgId == 0x01)
		{
			whether_set_resource_info(businessMsg.data);
		}
		else if (businessMsg.msgId == 0x03) //文件接收结果
		{
			whether_set_resource_info(businessMsg.data);
		}
		else if (businessMsg.msgId == 0x04) //查看设备升级结果
		{
			whether_upgrade_succeed(businessMsg.data);
		}
		else if (businessMsg.msgId == 0x05) //下发文件
		{
			char *fileName_system_path = join(source_path, SYSTEM_PATH);
			;
			send_resource(businessMsg.data, fileName_system_path, 1);
		}
		else if (businessMsg.msgId == 0x08) //获取升级配置文件
		{
			printf("[voice_control] config.json: %s", businessMsg.data);
		}
		break;

	default:
		break;
	}
	return 0;
}
/*用于显示离线命令词识别结果*/
Effective_Result show_result(char *string) //
{
	Effective_Result current = {};
	std::string word;
	int score = 0;
	if (smartpension_asr::parse(string, word, score, sizeof(current.effective_word)))
	{
		current.effective_confidence = score;
		std::memcpy(current.effective_word, word.c_str(), word.size() + 1);
	}
	return current;
}

/*获取离线命令词识别结果*/
bool Get_Offline_Recognise_Result(xf_mic_asr_offline::Get_Offline_Result_srv::Request &req,
								  xf_mic_asr_offline::Get_Offline_Result_srv::Response &res)
{
	if (external_asr) {
		res.result = "fail"; res.fail_reason = "external_asr_active"; res.text = "";
		return true;
	}
	std::lock_guard<std::mutex> session_guard(recognition_session_mutex);
	const bool continuous_session = innovation_mode_active.load();
	const unsigned long session_wake = wake_generation.load();
	if (voice_output_active.load() || (continuous_session && !innovation_listening_active.load()))
	{
		res.result = "fail"; res.fail_reason = "playback_deferred"; res.text = "";
		return true;
	}
	bool playback_interrupted = false;
	const int required_confidence = req.confidence_threshold > 0 ? req.confidence_threshold : confidence;
	offline_recognise_switch = req.offline_recognise_start;
	if (offline_recognise_switch == 1) //如果是离线识别模式
	{
		audio_gate.stop();
		recognition_requested_at.store(ros::WallTime::now().toSec());
		recognition_state("preparing");

/*
		ROS_INFO("open the offline recognise mode ...\n");
		const char *file = join(source_path, DENOISE_SOUND_PATH);
		remove(file);
		start_to_record_denoised_sound();
		int time_per = time_per_order;
		if (req.time_per_order > 0)
		{
			time_per = req.time_per_order;
		}
		while (time_per--)
		{
			sleep(1);
		}
		finish_to_record_denoised_sound();
		char *pcm_path = join(source_path, DENOISE_SOUND_PATH);
		std::string transfom_pcm = pcm_path;
		unsigned char *unsignend_pcm_path = (unsigned char *)transfom_pcm.c_str();
		std::string begin = "fo|";
		char *jet_path = join((begin + source_path), ASR_RES_PATH);
		char *grammer_build_path = join(source_path, GRM_BUILD_PATH);
		char *bnf_path = join(source_path, GRM_FILE);
		
		Recognise_Result result = deal_with(unsignend_pcm_path, jet_path, grammer_build_path, bnf_path, LEX_NAME);
*/

		//start_to_record_denoised_sound();
		/*[1-2].开始创建一次语音识别了,首先传递了一些参数,作为QISRbegin()的输入]*/
		whether_finised = 0;
		whole_result = nullptr;
		int ret = 0;
		ret = create_asr_engine(&asr_data);
		if (MSP_SUCCESS != ret)
		{
#if whether_print_log
			printf("[voice_control] --[01]创建语音识别引擎失败！\n");
#endif
			res.result = "fail"; res.fail_reason = "engine_create_failed"; res.text = "";
			recognition_state("engine_error");
			return true;
		}
		audio_gate.begin(session_wake);
		int record_result = start_to_record_denoised_sound();
		if (record_result != 0) {
			audio_gate.stop(); delete_asr_engine();
			res.result = "fail"; res.fail_reason = "record_start_failed"; res.text = "";
			recognition_state("record_error");
			ROS_WARN("[asr] microphone record start failed: %d", record_result);
			return true;
		}
		set_target_led_on(set_led_id);

		printf("[voice_control] -->>>>>开始一次语音识别！\n");


		// 使用真实墙钟而不是进程 CPU 时间；原忙等会让配置的15秒在多线程
		// 负载下约3秒就结束。短暂休眠同时避免识别期间占满一个CPU核心。
		double timeout_seconds = req.time_per_order > 0 ? req.time_per_order : time_per_order;
		ros::WallTime start = ros::WallTime::now();
		while (ros::ok() && whether_finised != 1)
		{
			if (session_wake != wake_generation.load() || voice_output_active.load() || (continuous_session &&
			    (!innovation_mode_active.load() || !innovation_listening_active.load())))
			{
				playback_interrupted = true;
				break;
			}
			double total_time = (ros::WallTime::now() - start).toSec();
			if (total_time > timeout_seconds)
			{
				cout << "[voice_control] 超出离线命令词最长识别时间\n"
					 << endl;
				break;
			}
			ros::WallDuration(0.01).sleep();
		}
		audio_gate.stop();
		finish_to_record_denoised_sound();
		set_target_led_on(99);
		usleep(300000);


		if (playback_interrupted || voice_output_active.load())
		{
			res.result = "fail"; res.fail_reason = "playback_deferred"; res.text = "";
		}
		else if (whole_result != nullptr && whole_result[0] != '\0')
		{
			//printf(">>>>>全部返回结果:　[ %s ]\n", whole_result);
			Effective_Result effective_ans = show_result(whole_result);
			if (effective_ans.effective_word[0] != '\0' && effective_ans.effective_confidence >= required_confidence)
			{
				printf("[voice_control] -->>>>>是否识别成功:　[ %s ]\n", "是");
				printf("[voice_control] -->>>>>关键字的置信度: [ %d ]\n", effective_ans.effective_confidence);
				printf("[voice_control] -->>>>>关键字识别结果: [ %s ]\n", effective_ans.effective_word);
				/*发布结果*/
				//control_jetbot(effective_ans.effective_word);
				res.result = "ok";
				res.fail_reason = "";
				res.text = effective_ans.effective_word; // SDK 输出已是 UTF-8，避免二次本地编码转换。
				
				std_msgs::String msg;
				msg.data = effective_ans.effective_word;
				voice_words_pub.publish(msg);
				
			}
			else
			{
				printf("[voice_control] -->>>>>是否识别成功:　[ %s ]\n", "否");
				printf("[voice_control] -->>>>>关键字的置信度: [ %d ]\n", effective_ans.effective_confidence);
				printf("[voice_control] -->>>>>关键字置信度较低，文本不予显示\n");
				ROS_WARN("[asr] rejected score=%d threshold=%d text=%s", effective_ans.effective_confidence,
				         required_confidence, effective_ans.effective_word);
				res.result = "fail";
				res.fail_reason = "low_confidence error or 11212_license_expired_error";
				res.text = " ";
			}
		}
		else
		{
			res.result = "fail";
			res.fail_reason = "no_valid_sound error";
			res.text = " ";
			printf("[voice_control] -->>>>>未能检测到有效声音,请重试\n");
		}
		whole_result = nullptr;
		/*[1-3]语音识别结束]*/
		delete_asr_engine();
		recognition_state(playback_interrupted ? "paused" : "idle");
		//is_awake = 0;
		
	}
	printf(" \n");
	printf(" \n");
	//ROS_INFO("close the offline recognise mode ...\n");
	return true;
}
/*
content:获取麦克风音频,if msg==1,开启录音并实时发布，若msg==0,关闭录音
data :20200407 PM
*/
bool Record_Start(xf_mic_asr_offline::Start_Record_srv::Request &req, xf_mic_asr_offline::Start_Record_srv::Response &res)
{
	if (external_asr) {
		res.result = "fail"; res.fail_reason = "external_asr_active"; return true;
	}
	if (req.whether_start == 1)
	{
		ROS_INFO("[voice_control] got topic request,start to record ...\n");
		int ret1 = start_to_record_denoised_sound();
		if (ret1 == 0)
		{
			res.result = "ok";
			res.fail_reason = "";
		}
		else
		{
			res.result = "fail";
			res.fail_reason = "mic_did_not_open_error";
		}
	}
	else if (req.whether_start == 0)
	{
		ROS_INFO("[voice_control] got topic request,stop to record ...\n");
		int ret2 = finish_to_record_denoised_sound();
		if (ret2 == 0)
		{
			res.result = "ok";
			res.fail_reason = "";
		}
		else
		{
			res.result = "fail";
			res.fail_reason = "mic_did_not_open_error";
		}
	}
	return true;
}

/*
content:设置麦克风唤醒词4-6汉字
data :20200407 PM
*/
bool Set_Awake_Word(xf_mic_asr_offline::Set_Awake_Word_srv::Request &req,
					xf_mic_asr_offline::Set_Awake_Word_srv::Response &res)
{
	ROS_INFO("[voice_control] got request,start to correct awake word ...\n");
	if (strlen(req.awake_word.c_str()) >= 12 && strlen(req.awake_word.c_str()) <= 18) //4-6个汉字
	{
		Set_request_awake_word = false;
		int ret = set_awake_word(const_cast<char *>(req.awake_word.c_str()));
		if (ret == -3)
		{
			res.result = "fail";
			res.fail_reason = "mic_did_not_open_error";
			return true;
		}
		clock_t startTime, endTime;
		startTime = clock(); //计时开始
		while (!Set_request_awake_word)
		{
			endTime = clock();											  //计时开始
			if ((double)(endTime - startTime) / CLOCKS_PER_SEC > TIMEOUT) //等待时间大于5秒
			{
				res.result = "fail";
				res.fail_reason = "timeout_error";
				Set_request_awake_word = false;
				return true;
			}
		}
		Set_request_awake_word = false;
		res.result = "ok";
		res.fail_reason = "";
	}
	else
	{
		ROS_INFO("[voice_control] got request,stop to correct awake word...\n");
		res.result = "fail";
		res.fail_reason = "invalid_awake word";
	}
	return true;
}

/*
content:设置灯亮,输入参数为0-11.99表示灯光关闭
data :20200407 PM
*/
bool Set_Led_On(xf_mic_asr_offline::Set_Led_On_srv::Request &req,
				xf_mic_asr_offline::Set_Led_On_srv::Response &res)
{
	ROS_INFO("[voice_control] got topic request,start to make the target led on ...\n");
	char str[256] = {0};
	sprintf(str, "%d", req.led_id);
	int ret1 = isnumber(str, 2);
	if (ret1 == 0)
	{
		if (req.led_id >= 0 && req.led_id <= 11 || req.led_id == 99)
		{
			int ret2 = set_target_led_on(req.led_id);
			if (ret2 == 0)
			{
				clock_t startTime, endTime;
				startTime = clock(); //计时开始
				while (!Set_request_led_id)
				{
					endTime = clock();											  //计时开始
					if ((double)(endTime - startTime) / CLOCKS_PER_SEC > TIMEOUT) //等待时间大于5秒
					{
						res.result = "fail";
						res.fail_reason = "timeout_error";
						Set_request_led_id = false;
						return true;
					}
				}
				Set_request_led_id = false;
				res.result = "ok";
				res.fail_reason = "";
			}
			else if (ret1 == -3)
			{
				res.result = "fail";
				res.fail_reason = "mic_did_not_open_error";
			}
		}
		else
		{
			res.result = "fail";
			res.fail_reason = "incorrect_led_id_error";
		}
	}
	else
	{
		res.result = "fail";
		res.fail_reason = "incorrect_led_id_error";
	}
	return true;
}

/*
content:设置主麦克风,麦克风共6个,输入参数为0-5.
data :20200407 PM
*/
bool Set_Major_Mic(xf_mic_asr_offline::Set_Major_Mic_srv::Request &req,
				   xf_mic_asr_offline::Set_Major_Mic_srv::Response &res)
{
	ROS_INFO("[voice_control] got topic request,start to make the target led on ...\n");
	char str[256] = {0};
	sprintf(str, "%d", req.mic_id);
	int ret1 = isnumber(str, 1);
	if (ret1 == 0)
	{
		if (req.mic_id >= 0 && req.mic_id <= 5)
		{
			int led_id = get_led_based_mic_id(req.mic_id);
			if (led_id == -3)
			{
				res.result = "fail";
				res.fail_reason = "mic_did_not_open_error";
			}
			else if (led_id == -2)
			{
				res.result = "fail";
				res.fail_reason = "incorrect_mic_id_error";
			}
			else
			{
				int ret2 = set_major_mic_id(req.mic_id);
				//if (whether_finised == 0)
				//{
					int ret3 = set_target_led_on(led_id);
				//}
				
				if (ret2 != -3 && ret2 != -2 && ret3 != -3 && ret3 != -2)
				{
					clock_t startTime, endTime;
					startTime = clock(); //计时开始
					while (!Set_request_mic_id && !Set_request_led_id)
					{
						endTime = clock();											  //计时开始
						if ((double)(endTime - startTime) / CLOCKS_PER_SEC > TIMEOUT) //等待时间大于5秒
						{
							res.result = "fail";
							res.fail_reason = "timeout_error";
							Set_request_mic_id = false;
							return true;
						}
					}
					Set_request_mic_id = false;
					
					res.result = "ok";
					res.fail_reason = "";
					
					set_led_id = led_id;
					//printf("led_id= %d\n",led_id);
					//printf("mic_id= %d\n",major_mic_id);
					
				}
				else if(ret2 == -3 || ret3 == -3) 
				{
					res.result = "fail";
					res.fail_reason = "mic_did_not_open_error";
				}
			}
		}
		else
		{
			res.result = "fail";
			res.fail_reason = "incorrect_mic_id_error";
		}
	}
	else
	{
		res.result = "fail";
		res.fail_reason = "incorrect_mic_id_error";
	}
	return true;
}


/*
content:获取主麦克风编号,当请求1时,调用该接口.
*/
bool Get_Major_Mic(xf_mic_asr_offline::Get_Major_Mic_srv::Request &req,
				   xf_mic_asr_offline::Get_Major_Mic_srv::Response &res)
{
	if (req.get_major_id == 1)
	{
		ROS_INFO("[voice_control] got request,start to get the major mic id ...\n");
		Get_request_mic_id = false;
		get_major_mic_id();
		clock_t startTime, endTime;
		startTime = clock(); //计时开始
		while (!Get_request_mic_id)
		{
			endTime = clock();											  //计时开始
			if ((double)(endTime - startTime) / CLOCKS_PER_SEC > TIMEOUT) //等待时间大于5秒
			{
				res.result = "fail";
				res.fail_reason = "timeout_error";
				Get_request_mic_id = false;
				return true;
			}
		}
		res.result = "ok";
		res.mic_id = major_mic_id;
		Get_request_mic_id = false;
	}
	return true;
}


/*
content:获取主麦克风编号,当请求1时,调用该接口.
*/
bool Get_Awake_Angle(xf_mic_asr_offline::Get_Awake_Angle_srv::Request &req,
					 xf_mic_asr_offline::Get_Awake_Angle_srv::Response &res)
{
	if (req.get_awake_angle == 1)
	{
		ROS_INFO("[voice_control] got request,start to get the major awake angle ...\n");
		clock_t startTime, endTime;
		startTime = clock(); //计时开始
		while (!Get_request_awake_angle)
		{
			endTime = clock();											  //计时开始
			if ((double)(endTime - startTime) / CLOCKS_PER_SEC > TIMEOUT) //等待时间大于5秒
			{
				res.result = "fail";
				res.fail_reason = "timeout_error";
				Get_request_awake_angle = false;
				return true;
			}
		}
		res.result = "ok";
		res.awake_angle = mic_angle;
	}
	return true;
}

/*程序入口*/
int main(int argc, char *argv[])
{
	ros::init(argc, argv, "voice_control");
	ros::NodeHandle ndHandle("~");
	ndHandle.param("/confidence", confidence, 0);//离线命令词识别置信度阈值
	ndHandle.param("/seconds_per_order", time_per_order, 3); //单次录制音频的时长
	ndHandle.param("wake_starts_comprehensive", wake_starts_comprehensive, false);
	ndHandle.param("external_asr", external_asr, false);
	if (external_asr) save_pcm_local = false;
	ndHandle.param("source_path", source_path, std::string("/home/EPRobot/robot_ws/src/xf_mic_asr_offline/"));
	ndHandle.param("/appid", appid, std::string("5fa0b8b9"));//appid，需要更换为自己的

	printf("-----confidence =%d\n",confidence);
	printf("-----time_per_order =%d\n",time_per_order);

	cout<<"[voice_control] source_path="<<source_path<<endl;
	cout<<"[voice_control] appid="<<appid<<endl;

	APPID = &appid[0];

	ros::NodeHandle n;

	/*　topic 发布实时音频文件*/
	pub_pcm = ndHandle.advertise<xf_mic_asr_offline::Pcm_Msg>(pcm_topic, 10);
	/*　topic 发布唤醒角度*/
	pub_awake_angle = ndHandle.advertise<std_msgs::Int32>(awake_angle_topic, 1);
	/*　topic 发布主麦克风*/
	major_mic_pub = ndHandle.advertise<std_msgs::Int8>(major_mic_topic, 1);


	voice_words_pub = n.advertise<std_msgs::String>(voice_words, 10);

	awake_flag_pub = n.advertise<std_msgs::Int8>(awake_flag, 1);
	recognition_state_pub = n.advertise<std_msgs::String>("/voice_recognition/state", 1, true);
	recognition_state("starting");


	/*srv　接收请求，开启录音或关闭录音*/
	ros::ServiceServer service_record_start = ndHandle.advertiseService("start_record_srv", Record_Start);

	/*srv　接收请求，返回离线命令词识别结果*/
	ros::ServiceServer service_get_wav_list = ndHandle.advertiseService("get_offline_recognise_result_srv", Get_Offline_Recognise_Result);

	/*srv 设置主麦克风*/
	ros::ServiceServer service_set_major_mic = ndHandle.advertiseService("set_major_mic_srv", Set_Major_Mic);

	/*srv 获取主麦克风*/
	ros::ServiceServer service_get_major_mic = ndHandle.advertiseService("get_major_mic_srv", Get_Major_Mic);

	/*srv 设置主麦克风*/
	ros::ServiceServer service_set_led_on = ndHandle.advertiseService("set_target_led_on_srv", Set_Led_On);

	/*srv 修改唤醒词*/
	ros::ServiceServer service_set_awake_word = ndHandle.advertiseService("set_awake_word_srv", Set_Awake_Word);

	/*srv 获取当前唤醒角度*/
	ros::ServiceServer service_get_awake_angle = ndHandle.advertiseService("get_awake_angle_srv", Get_Awake_Angle);


	// 正常任务优先于独立小模型试验，先请试验采音器释放同一块 USB 麦克风。
	const char* user_home = std::getenv("HOME");
	if (user_home) {
		std::string trial = std::string(user_home) + "/.local/share/smartpension-asr-small/";
		std::ifstream marker(trial + "capture.pid");
		int trial_pid = 0; marker >> trial_pid;
		if (trial_pid > 0) {
			std::ifstream cmdline("/proc/" + std::to_string(trial_pid) + "/cmdline");
			std::string command((std::istreambuf_iterator<char>(cmdline)), std::istreambuf_iterator<char>());
			if (command.find("/mic_capture_trial.py") != std::string::npos) {
				std::ofstream stop(trial + "stop-trial"); stop << "normal_voice_start"; stop.close();
				ROS_INFO("Waiting for standalone ASR trial to release microphone");
				for (int i=0; i<60 && ros::ok(); ++i) {
					std::ifstream active(trial + "capture.pid");
					if (!active.good()) break;
					ros::WallDuration(.05).sleep();
				}
			}
		}
	}
	hid_device *handle = NULL;
	handle = hid_open();//开启麦克风设备

	if (!handle)
	{
		printf("[voice_control] -->>>>>无法打开麦克风设备，尝试重新连接进行测试\n");
		return -1;
	}
	printf("[voice_control] -->>>>>成功打开麦克风设备\n");
	protocol_proc_init(send_to_usb_device, recv_from_usb_device, business_proc_callback, err_proc);
	get_system_status();//获取麦克风状态，是否正常工作



	std::string begin = "fo|";
	//std::string quit_begin = source_path;
	char *jet_path = join((begin + source_path), ASR_RES_PATH);
	char *grammer_path = join(source_path, GRM_BUILD_PATH);
	char *bnf_path = join(source_path, GRM_FILE);
	//IN_PCM = join(source_path, IN_PCM);
	//[1-1] 通用登录及语法构建
	
	if (!external_asr) initial_asr_paramers(jet_path, grammer_path, bnf_path, LEX_NAME);
	if (external_asr) { free(jet_path); free(grammer_path); free(bnf_path); }
	


	sleep(1);
	if (!is_boot)
	{
		printf("[voice_control] -->>>>>开机中，请稍等！\n");
	}
	while (!is_boot && ros::ok())
	{
		if (is_reboot)
		{
			break;
		}
		ros::WallDuration(.02).sleep();
	}
	if (!ros::ok()) { hid_close(); return 0; }
	printf("[voice_control] -->>>>>开机成功！\n");
	set_awake_word(awake_words);
	
	
	ros::AsyncSpinner spinner(3);
	ros::Subscriber speech_sub = n.subscribe("/voice_speaking", 20, speech_output_state);
	ros::Subscriber innovation_sub = n.subscribe("/innovation/active", 10, innovation_mode_state);
	ros::Subscriber innovation_listen_sub = n.subscribe("/innovation/listening", 10, innovation_listening_state);
	spinner.start();
	if (external_asr) {
		// 采音常开、识别门控由新模型节点管理；硬件唤醒和声源选择仍由本驱动负责。
		// 冷启动时 major_mic_id 为 -1，0 不是有效主麦，会导致设备不出 PCM。
		// 先选一个中心主麦作为安全默认值，唤醒事件再按声源角度覆盖。
		if (major_mic_id < 0 || major_mic_id > 5 || major_mic_id == 0) {
			major_mic_id = 3;
			int default_led = get_led_based_mic_id(major_mic_id);
			if (default_led >= 0) {
				set_major_mic_led_on(major_mic_id, default_led);
			} else {
				set_major_mic_id(major_mic_id);
			}
			ROS_INFO("[asr] default major mic set to %d (led %d) before recording", major_mic_id, default_led);
		}
		if (start_to_record_denoised_sound() != 0) {
			recognition_state("record_error"); hid_close(); return 1;
		}
		recognition_state("microphone_ready");
		ROS_INFO("[asr] external streaming backend: 16000 Hz mono PCM on /mic/pcm/deno");
		ros::waitForShutdown();
		finish_to_record_denoised_sound(); hid_close(); return 0;
	}
	if (major_mic_id>5 || major_mic_id<0)
	{
		printf("[voice_control] -->>>>>未设置主麦，请唤醒或设置主麦\n");
	}
	while (ros::ok() && (major_mic_id>5 || major_mic_id<0))
	{
		sleep(1);
	}
	printf("[voice_control] -->>>>>设置主麦成功！\n");

	ros::waitForShutdown();

	hid_close();
	return 0;
}
