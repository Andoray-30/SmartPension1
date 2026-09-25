#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
by zly
imu_bias_corrector.py — 订阅 sensor_msgs/Imu，减去陀螺零偏后重新发布

"""
from __future__ import print_function

import math
import threading

import rospy
from sensor_msgs.msg import Imu


class ImuBiasCorrector(object):
    def __init__(self):
        self.input_topic = rospy.get_param('~input_topic', '/imu/data')
        self.output_topic = rospy.get_param('~output_topic', '/imu/data_corrected')
        self.bias = {
            'x': float(rospy.get_param('~bias_x', 0.0)),
            'y': float(rospy.get_param('~bias_y', 0.0)),
            'z': float(rospy.get_param('~bias_z', 0.0)),
        }
        self.auto = bool(rospy.get_param('~auto_calibrate', False))
        self.n_calib = int(rospy.get_param('~calibration_samples', 300))
        self.estimate_only = bool(rospy.get_param('~estimate_only', False))

        self.auto = self.auto or self.estimate_only

        self.deadband = abs(float(rospy.get_param('~deadband', 0.0)))
        self.axes = str(rospy.get_param('~calibrate_axes', 'xyz')).lower()
        for a in self.axes:
            if a not in 'xyz':
                rospy.logerr('calibrate_axes 只能包含 x/y/z，收到 "%s"' % self.axes)
                raise rospy.ROSInitException('bad calibrate_axes')
        # 可选：把 orientation_covariance[0] 置为 -1，声明该朝向估计不可用
        self.mark_orientation_unavailable = bool(
            rospy.get_param('~mark_orientation_unavailable', False))

        self.lock = threading.Lock()
        self.samples = []
        self.ready = not self.auto
        self.done = False

        self.pub = None
        if not self.estimate_only:
            self.pub = rospy.Publisher(self.output_topic, Imu, queue_size=10)
        self.sub = rospy.Subscriber(self.input_topic, Imu, self.cb, queue_size=10)

        if self.estimate_only:
            rospy.loginfo('【测量模式·只测不发】采集 %d 个静止样本后打印统计量并退出，'
                          '不会转发数据；如需转发请去掉 _estimate_only:=true'
                          % self.n_calib)
        elif self.auto:
            rospy.loginfo('【自标定模式】采集 %d 个样本估计零偏（作用于 %s 轴），'
                          '请保持机器人静止...' % (self.n_calib, self.axes.upper()))
        else:
            rospy.loginfo('【固定偏置模式】bias=(%.6f, %.6f, %.6f) rad/s%s'
                          % (self.bias['x'], self.bias['y'], self.bias['z'],
                             '' if self.deadband <= 0.0
                             else '  死区=%.4f rad/s (%.3f 度/s)'
                             % (self.deadband, self.deadband * 180 / math.pi)))

    # ---------------------------------------------------------------- 统计
    @staticmethod
    def _stats(vals):
        n = len(vals)
        m = sum(vals) / float(n)
        if n < 2:
            return m, 0.0, 0.0, 0.0
        var = sum((v - m) ** 2 for v in vals) / float(n - 1)
        sd = math.sqrt(var)
        se = sd / math.sqrt(n)
        if se > 0:
            t = abs(m) / se
        else:
            # 样本完全一致时标准误为 0：均值非零即为完美确定的偏置
            t = float('inf') if abs(m) > 1e-12 else 0.0
        return m, sd, se, t

    def _finish_calibration(self):
        sx = [s[0] for s in self.samples]
        sy = [s[1] for s in self.samples]
        sz = [s[2] for s in self.samples]

        if self.estimate_only:
            rospy.loginfo('================ 陀螺零偏测量结果 (%d 样本) ================' % len(sx))
            for name, vals in (('x', sx), ('y', sy), ('z', sz)):
                m, sd, se, t = self._stats(vals)
                flag = '显著偏置' if t >= 3.0 else '看不出偏置'
                rospy.loginfo('gyro_%s: 均值=%+.6f rad/s  标准差=%.6f  标准误=%.6f  t=%.1f  -> %s'
                              % (name, m, sd, se, t, flag))
            mz = self._stats(sz)[0]
            rospy.loginfo('换算: gyro_z = %.4f 度/s = %.3f 度/min = %.1f 度/h'
                          % (mz * 180 / math.pi, mz * 180 / math.pi * 60, mz * 180 / math.pi * 3600))
            rospy.loginfo('建议参数: _bias_x:=%.6f _bias_y:=%.6f _bias_z:=%.6f'
                          % (self._stats(sx)[0], self._stats(sy)[0], mz))
            rospy.loginfo('判据: 把 gyro_z 均值换成 rad/s 后，应与 tf_echo odom base_link '
                          '测出的 yaw 漂移速率接近')
            rospy.loginfo('============================================================')
            self.done = True
            return

        for idx, name in enumerate('xyz'):
            if name not in self.axes:
                continue
            vals = (sx, sy, sz)[idx]
            m, sd, se, t = self._stats(vals)
            self.bias[name] = m
            rospy.loginfo('标定 gyro_%s: 均值=%+.6f rad/s (标准差 %.6f, t=%.1f)'
                          % (name, m, sd, t))
        rospy.loginfo('标定完成，开始转发到 %s' % self.output_topic)

    # ---------------------------------------------------------------- 处理
    def _correct(self, value, axis):
        """先扣偏置，再可选地施加死区。

        顺序很重要：死区必须作用在扣除偏置之后的残余上。
        若直接对原始值设阈值，由于残余噪声与偏置同量级，
        阈值必须大于「|偏置| + 3σ」才能压住，会带来很大的旋转盲区。
        """
        v = value - self.bias[axis]
        if self.deadband > 0.0 and abs(v) < self.deadband:
            v = 0.0
        return v

    # ---------------------------------------------------------------- 回调
    def cb(self, msg):
        with self.lock:
            if self.done:
                return
            if self.auto and not self.ready:
                self.samples.append((msg.angular_velocity.x,
                                     msg.angular_velocity.y,
                                     msg.angular_velocity.z))
                if len(self.samples) == 1 or len(self.samples) % 50 == 0:
                    rospy.loginfo('  采集中 %d/%d' % (len(self.samples), self.n_calib))
                if len(self.samples) >= self.n_calib:
                    self._finish_calibration()
                    self.ready = True
                return

        if self.estimate_only:
            return

        out = Imu()
        out.header = msg.header
        out.orientation = msg.orientation
        out.orientation_covariance = list(msg.orientation_covariance)
        if self.mark_orientation_unavailable:
            out.orientation_covariance[0] = -1.0

        out.angular_velocity.x = self._correct(msg.angular_velocity.x, 'x')
        out.angular_velocity.y = self._correct(msg.angular_velocity.y, 'y')
        out.angular_velocity.z = self._correct(msg.angular_velocity.z, 'z')
        out.angular_velocity_covariance = list(msg.angular_velocity_covariance)

        out.linear_acceleration = msg.linear_acceleration
        out.linear_acceleration_covariance = list(msg.linear_acceleration_covariance)
        self.pub.publish(out)

    def spin(self):
        rate = rospy.Rate(10)
        while not rospy.is_shutdown():
            if self.done:
                return
            try:
                rate.sleep()
            except rospy.ROSInterruptException:
                return


def main():
    # 故意不用 anonymous：匿名节点的私有参数命名空间会带上随机后缀，
    # 写进 launch 的 <param> 容易对不上。中继节点用固定名字即可。
    rospy.init_node('imu_bias_corrector', anonymous=False, disable_signals=True)
    try:
        node = ImuBiasCorrector()
    except Exception as e:
        rospy.logerr('初始化失败: %s' % e)
        return 1
    node.spin()
    return 0


if __name__ == '__main__':
    main()
