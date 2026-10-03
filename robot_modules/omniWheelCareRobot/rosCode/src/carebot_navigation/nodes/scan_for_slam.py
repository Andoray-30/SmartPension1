#!/usr/bin/python2
# -*- coding: utf-8 -*-
"""Give Gmapping a stable angular grid without inventing range measurements."""

import math


def resample_scan(ranges, intensities, angle_min, angle_increment,
                  beam_count, range_min, range_max):
    """Nearest-neighbour angular resampling; invalid returns stay unobserved."""
    if len(ranges) < 2 or beam_count < 2 or angle_increment == 0:
        raise ValueError("scan needs at least two beams and a nonzero increment")
    increment = angle_increment * (len(ranges) - 1) / (beam_count - 1)
    output_ranges = []
    output_intensities = []
    for i in range(beam_count):
        source_index = int(i * (len(ranges) - 1.0) / (beam_count - 1) + 0.5)
        value = ranges[source_index]
        if math.isnan(value) or math.isinf(value) or not range_min <= value <= range_max:
            value = float("inf")
        output_ranges.append(value)
        if len(intensities) == len(ranges):
            output_intensities.append(intensities[source_index])
    return output_ranges, output_intensities, increment


def main():
    import rospy
    from sensor_msgs.msg import LaserScan

    rospy.init_node("scan_for_slam")
    beam_count = int(rospy.get_param("~beam_count", 1008))
    maximum_range = float(rospy.get_param("~max_range", 8.0))
    if beam_count < 2 or maximum_range <= 0:
        raise ValueError("invalid beam_count or max_range")
    publisher = rospy.Publisher("scan_slam", LaserScan, queue_size=2)

    def callback(scan):
        result = LaserScan()
        result.header = scan.header
        result.range_min = scan.range_min
        result.range_max = min(scan.range_max, maximum_range)
        if result.range_max <= result.range_min:
            rospy.logerr_throttle(2.0, "Invalid laser range limits")
            return
        try:
            result.ranges, result.intensities, result.angle_increment = resample_scan(
                scan.ranges, scan.intensities, scan.angle_min,
                scan.angle_increment, beam_count, result.range_min, result.range_max)
        except ValueError as error:
            rospy.logerr_throttle(2.0, str(error))
            return
        result.angle_min = scan.angle_min
        result.angle_max = result.angle_min + result.angle_increment * (beam_count - 1)
        result.scan_time = scan.scan_time
        result.time_increment = scan.time_increment * (len(scan.ranges) - 1) / (beam_count - 1)
        publisher.publish(result)

    rospy.Subscriber("scan_filtered", LaserScan, callback, queue_size=2,
                     tcp_nodelay=True)
    rospy.spin()


if __name__ == "__main__":
    main()
