#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""使用内存替身测试实际任务回调；不连接 ROS、不向车或家居发送消息。"""
from __future__ import unicode_literals
import os
import sys
import shutil
import tempfile
import threading
import types
import unittest
try:
    import requests
except ImportError:
    requests=types.ModuleType(str('requests'))
    requests.Session=lambda: type(str('EmptySession'),(),{})()
    sys.modules['requests']=requests
try:
    import Queue as queue
except ImportError:
    import queue
try:
    import importlib.util
except ImportError:
    import imp

PACKAGE=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0,os.path.join(PACKAGE,'src'))

class Msg(object):
    def __init__(self,data=None): self.data=data

class Pub(object):
    def __init__(self): self.messages=[]
    def publish(self,msg): self.messages.append(msg.data)

for name in ('rospy','actionlib','rospkg','actionlib_msgs','actionlib_msgs.msg',
             'geometry_msgs','geometry_msgs.msg','move_base_msgs','move_base_msgs.msg',
             'std_msgs','std_msgs.msg'):
    sys.modules[name]=types.ModuleType(str(name))
rospy=sys.modules['rospy']
rospy.get_param=lambda key,default=None: default
rospy.is_shutdown=lambda: False
rospy.Duration=lambda seconds: seconds
for method in ('logwarn','logerr','loginfo','logfatal'):
    setattr(rospy,method,lambda *args: None)
for name in ('Bool','String','Int8'): setattr(sys.modules['std_msgs.msg'],name,Msg)
class GoalStatus(object): SUCCEEDED=3
sys.modules['actionlib_msgs.msg'].GoalStatus=GoalStatus
sys.modules['geometry_msgs.msg'].PoseWithCovarianceStamped=Msg
sys.modules['move_base_msgs.msg'].MoveBaseAction=Msg
class Goal(object):
    def __init__(self):
        self.target_pose=types.ModuleType(str('pose'))
        self.target_pose.header=types.ModuleType(str('header'))
sys.modules['move_base_msgs.msg'].MoveBaseGoal=Goal
class Geo(object):
    def __init__(self,*args): self.args=args
for name in ('Pose','Point','Quaternion'): setattr(sys.modules['geometry_msgs.msg'],name,Geo)
rospy.Time=type(str('Time'),(),{str('now'):staticmethod(lambda: 123)})
route_stub=types.ModuleType(str('carebot_navigation.route_config'))
route_stub.load_route_config=lambda path: None
sys.modules['carebot_navigation.route_config']=route_stub

path=os.path.join(PACKAGE,'nodes','innovation_memory_task.py')
if sys.version_info[0]>=3:
    spec=importlib.util.spec_from_file_location('innovation_task_under_test',path)
    module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
else:
    module=imp.load_source('innovation_task_under_test',path)
from carebot_navigation.innovation_memory import MemoryStore,GoalMailbox,InspectionTour

class Client(object):
    def __init__(self): self.cancels=0; self.sent=[]; self.during_wait=None
    def cancel_goal(self): self.cancels+=1
    def wait_for_server(self,timeout): return True
    def send_goal(self,goal): self.sent.append(goal)
    def wait_for_result(self,timeout):
        if self.during_wait:
            callback,self.during_wait=self.during_wait,None; callback()
        return True
    def get_state(self): return 3

class TaskTest(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.mkdtemp(prefix='memory-task-test-')
        task=module.InnovationMemoryTask.__new__(module.InnovationMemoryTask)
        self.task=task
        task.lock=threading.RLock(); task.changed=threading.Condition(task.lock)
        task.active=False; task.external_active=False; task.session_id=0
        task.mailbox=GoalMailbox(); task.client=Client(); task.goal_owned=False
        task.locations={key:Geo(key) for key in ('A','B','C','D','HOME')}; task.frame='map'
        task.store=MemoryStore(os.path.join(self.directory,'memory.sqlite3'),task.locations)
        task.speech_queue=queue.Queue(); task.device_queue=queue.Queue()
        task.speaking=False; task.speech_busy=False; task.speech_epoch=0
        task.tour=InspectionTour(['B','A']); task.dwell_pending=False; task.patrol_paused=False
        task.next_patrol=0; task.last_command=(None,0)
        task.dialog_until=0; task.running_job=None
        task.ready=True; task.pending_initial_stamp=None; task.own_initial_stamp=None
        for name in ('voice_pub','mode_pub','motion_owner_pub','listening_pub','status_pub','initial_pub'):
            setattr(task,name,Pub())

    def tearDown(self):
        self.task.store.close(); shutil.rmtree(self.directory)

    def voice(self,text): self.task.on_voice(Msg(text))

    def start(self): self.voice('启动创新功能')

    def test_start_uses_new_mode_without_motion(self):
        self.start(); self.assertTrue(self.task.active)
        self.assertEqual(self.task.client.sent,[])
        self.assertEqual(self.task.mode_pub.messages,[True])

    def test_original_comprehensive_owns_motion(self):
        self.task.external_active=True; self.start()
        self.assertFalse(self.task.active)
        self.assertEqual(self.task.motion_owner_pub.messages,[])

    def test_inactive_ignores_memory_and_device(self):
        self.voice('眼镜放在书房'); self.voice('开灯')
        self.assertIsNone(self.task.store.lookup('眼镜'))
        self.assertTrue(self.task.device_queue.empty())

    def test_remember_does_not_interrupt_navigation(self):
        self.start(); self.task.goal_owned=True
        self.voice('帮我记住眼镜放在书房')
        self.assertEqual(self.task.store.lookup('眼镜')['point'],'B')
        self.assertEqual(self.task.client.cancels,0)

    def test_find_preempts_only_our_goal(self):
        self.start(); self.task.goal_owned=True
        self.task.store.remember('眼镜','D'); self.voice('找眼镜')
        self.assertEqual(self.task.mailbox.pending['point'],'D')
        self.assertTrue(self.task.patrol_paused)
        self.assertEqual(self.task.client.cancels,1)

    def test_missing_item_does_not_move(self):
        self.start(); self.voice('找眼镜')
        self.assertIsNone(self.task.mailbox.pending)

    def test_light_does_not_preempt_navigation(self):
        self.start(); self.task.goal_owned=True; self.voice('打开卧室灯')
        self.assertEqual(self.task.device_queue.get_nowait(),(True,self.task.session_id))
        self.assertEqual(self.task.client.cancels,0)

    def test_stop_only_cancels_owned_goal(self):
        self.start(); self.task.goal_owned=True; self.voice('关闭创新模式')
        self.assertFalse(self.task.active)
        self.assertEqual(self.task.client.cancels,1)
        self.assertFalse(self.task.listening_pub.messages[-1])

    def test_stop_does_not_cancel_others_goal(self):
        self.start(); self.voice('关闭创新模式')
        self.assertEqual(self.task.client.cancels,0)

    def test_external_takeover_does_not_release_its_lock(self):
        self.start(); self.task.goal_owned=True
        self.task.on_external(Msg(True))
        self.assertFalse(self.task.active)
        self.assertEqual(self.task.motion_owner_pub.messages,[True])

    def test_echo_does_not_execute_light_command(self):
        self.start(); self.task.speaking=True; self.voice('开灯')
        self.assertTrue(self.task.device_queue.empty())

    def test_mode_keyword_echo_does_not_start_or_stop(self):
        self.task.speaking=True; self.voice('创新功能')
        self.assertFalse(self.task.active)
        self.task.speaking=False; self.voice('我想体验创新功能')
        self.assertTrue(self.task.active)
        self.task.speaking=True; self.voice('关闭创新功能')
        self.assertTrue(self.task.active)

    def test_wake_interrupts_patrol_and_clears_old_speech(self):
        self.start(); task=self.task
        job=dict(point='A',item=None,kind='patrol',revision=task.mailbox.revision)
        task.running_job=job; task.goal_owned=True
        task.on_awake(Msg(1))
        self.assertEqual(task.client.cancels,1)
        self.assertFalse(task.mailbox.current(job))
        self.assertTrue(task.speech_queue.empty())
        self.assertGreater(task.dialog_until,module.time.time())
        self.assertFalse(task.patrol_paused)
        self.voice('钥匙放在书房')
        self.assertEqual(task.store.lookup('钥匙')['point'],'B')

    def test_wake_preserves_find_goal_until_conversation_finishes(self):
        self.start(); task=self.task
        job=task.mailbox.replace('B','钥匙'); task.mailbox.take()
        task.running_job=job; task.goal_owned=True
        task.on_awake(Msg(1))
        self.assertEqual(task.mailbox.pending['point'],'B')
        self.assertEqual(task.mailbox.pending['item'],'钥匙')
        self.assertFalse(task.mailbox.current(job))

    def test_existing_localization_never_resets_home(self):
        self.start(); job=self.task.mailbox.replace('B')
        self.assertTrue(self.task.ensure_localization(job,self.task.session_id))
        self.assertEqual(self.task.initial_pub.messages,[])

    def test_ordered_tour_dwells_and_returns_home(self):
        self.start(); task=self.task; task.next_patrol=0
        visited=[]
        for point in ('B','A'):
            job=task.choose_job(); visited.append(job['point'])
            self.assertEqual(job['point'],point)
            task.complete_job(job,task.session_id)
            self.assertIsNone(task.choose_job())
            self.assertGreaterEqual(task.next_patrol,module.time.time()+29)
            task.next_patrol=0
        home=task.choose_job(); visited.append(home['point'])
        self.assertEqual(home['kind'],'tour_return')
        task.complete_job(home,task.session_id)
        self.assertEqual(visited,['B','A','HOME'])
        self.assertTrue(task.tour.home)
        self.assertTrue(task.active)
        self.assertIsNone(task.choose_job())

    def test_find_detour_keeps_unfinished_tour_and_auto_resumes(self):
        self.start(); task=self.task; task.next_patrol=0
        task.complete_job(task.choose_job(),task.session_id)
        task.store.remember('钥匙','D')
        self.voice('找钥匙')
        find=task.choose_job()
        self.assertEqual(find['point'],'D')
        task.complete_job(find,task.session_id)
        self.assertEqual(task.tour.index,1)
        self.assertFalse(task.patrol_paused)
        self.assertGreaterEqual(task.next_patrol,module.time.time()+9)
        task.next_patrol=0
        self.assertEqual(task.choose_job()['point'],'A')

    def test_find_after_tour_still_returns_home(self):
        self.start(); task=self.task; task.tour.finish_at_home()
        task.store.remember('钥匙','D')
        self.voice('找钥匙')
        task.complete_job(task.choose_job(),task.session_id)
        task.next_patrol=0
        self.assertEqual(task.choose_job()['point'],'HOME')

    def test_wake_during_bookroom_retries_same_station(self):
        self.start(); task=self.task; task.next_patrol=0
        old=task.choose_job(); task.running_job=old; task.goal_owned=True
        task.on_awake(Msg(1))
        self.assertEqual(task.tour.index,0)
        self.voice('钥匙放在卧室')
        self.assertEqual(task.store.lookup('钥匙')['point'],'D')
        task.next_patrol=0
        self.assertEqual(task.choose_job()['point'],'B')

    def test_manual_return_finishes_tour(self):
        self.start(); task=self.task
        self.voice('返回起点')
        task.complete_job(task.choose_job(),task.session_id)
        self.assertTrue(task.tour.home)
        self.assertTrue(task.patrol_paused)
        self.assertIsNone(task.choose_job())

    def test_resume_preserves_progress_unless_parked_home(self):
        self.start(); task=self.task; task.next_patrol=0
        task.complete_job(task.choose_job(),task.session_id)
        self.voice('暂停巡检'); self.voice('继续巡检')
        self.assertEqual(task.tour.index,1)
        task.tour.finish_at_home(); task.last_command=(None,0)
        self.voice('继续巡检')
        self.assertEqual(task.tour.index,0)

    def test_room_readings_match_new_tour(self):
        self.start(); task=self.task; seen=[]
        class Gateway(object):
            def number(self,key): seen.append(key); return 25
            def state(self,key): seen.append(key); return 'on'
        task.gateway=Gateway()
        task.inspect('B',task.session_id)
        self.assertEqual(seen,['illuminance','light'])
        seen[:]=[]
        task.inspect('A',task.session_id)
        self.assertEqual(seen,['temperature','humidity'])

    def test_navigation_uses_configured_pose(self):
        self.start(); job=self.task.mailbox.replace('B')
        self.assertTrue(self.task.navigate(job,self.task.session_id))
        self.assertEqual(self.task.client.sent[0].target_pose.pose.args,('B',))
        self.assertEqual(self.task.client.sent[0].target_pose.header.frame_id,'map')

    def test_new_find_during_navigation_invalidates_old_result(self):
        self.start(); job=self.task.mailbox.replace('B')
        self.task.store.remember('钥匙','D')
        self.task.client.during_wait=lambda:self.voice('找钥匙')
        self.assertFalse(self.task.navigate(job,self.task.session_id))
        self.assertEqual(self.task.mailbox.pending['point'],'D')
        self.assertEqual(self.task.client.cancels,1)

    def test_record_update_during_navigation_keeps_goal(self):
        self.start(); job=self.task.mailbox.replace('B')
        self.task.client.during_wait=lambda:self.voice('眼镜放在卧室')
        self.assertTrue(self.task.navigate(job,self.task.session_id))
        self.assertEqual(self.task.store.lookup('眼镜')['point'],'D')
        self.assertEqual(self.task.client.cancels,0)

class Response(object):
    def __init__(self,state): self.value=state
    def raise_for_status(self): pass
    def json(self): return {'state':self.value}

class Session(object):
    def __init__(self,state): self.value=state; self.posts=[]
    def get(self,*args,**kwargs): return Response(self.value)
    def post(self,*args,**kwargs): self.posts.append((args,kwargs)); return Response(self.value)

class GatewayTest(unittest.TestCase):
    def gateway(self,state='on'):
        params={'/home_ip':'localhost:8123','/token':'test-only-not-a-credential',
                '/light_id':'light.test','/temperature_id':'sensor.test'}
        gateway=module.HomeGateway(params.get)
        gateway.session=Session(state)
        return gateway

    def test_light_confirmed_against_returned_state(self):
        gateway=self.gateway('on')
        self.assertTrue(gateway.light(True,lambda:True))
        self.assertIn('/api/services/light/turn_on',gateway.session.posts[0][0][0])

    def test_unknown_sensor_not_reported_as_zero(self):
        self.assertRaises(ValueError,self.gateway('unknown').number,'temperature')

    def test_nonfinite_sensor_rejected(self):
        self.assertRaises(ValueError,self.gateway('nan').number,'temperature')

    def test_off_command_and_confirmation(self):
        gateway=self.gateway('off')
        self.assertTrue(gateway.light(False,lambda:True))
        self.assertIn('/api/services/light/turn_off',gateway.session.posts[0][0][0])

if __name__=='__main__': unittest.main()
