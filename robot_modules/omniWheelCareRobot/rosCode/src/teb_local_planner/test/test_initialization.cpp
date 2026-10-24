// SmartPension：退化路径必须保留正时间间隔，不依赖 ROS master 或车辆。
#include <gtest/gtest.h>
#include <teb_local_planner/timed_elastic_band.h>
#include <cmath>

namespace
{
void expectPositiveTimes(const teb_local_planner::TimedElasticBand& band)
{
  ASSERT_GE(band.sizePoses(), 3);
  ASSERT_EQ(band.sizeTimeDiffs(), band.sizePoses()-1);
  for (int i=0; i<band.sizeTimeDiffs(); ++i)
  {
    EXPECT_TRUE(std::isfinite(band.TimeDiff(i)));
    EXPECT_GT(band.TimeDiff(i), 0.0);
  }
}

TEST(Initialization, PureRotationPoseOverload)
{
  teb_local_planner::TimedElasticBand band;
  ASSERT_TRUE(band.initTrajectoryToGoal(teb_local_planner::PoseSE2(0,0,M_PI),
                                      teb_local_planner::PoseSE2(0,0,0),0,0.4,3));
  expectPositiveTimes(band);
}

TEST(Initialization, PureRotationPlanOverload)
{
  std::vector<geometry_msgs::PoseStamped> plan(3);
  for (int i=0; i<3; ++i)
    plan[i].pose.orientation = tf::createQuaternionMsgFromYaw(M_PI*(2-i)/2);
  teb_local_planner::TimedElasticBand band;
  ASSERT_TRUE(band.initTrajectoryToGoal(plan,0.4,true,3));
  expectPositiveTimes(band);
}

TEST(Initialization, IdenticalPoses)
{
  std::vector<geometry_msgs::PoseStamped> plan(2);
  plan[0].pose.orientation.w = plan[1].pose.orientation.w = 1;
  teb_local_planner::TimedElasticBand band;
  ASSERT_TRUE(band.initTrajectoryToGoal(plan,0.4,false,3));
  expectPositiveTimes(band);
}

TEST(Initialization, NormalTranslationUnchanged)
{
  teb_local_planner::TimedElasticBand band;
  ASSERT_TRUE(band.initTrajectoryToGoal(teb_local_planner::PoseSE2(0,0,0),
                                      teb_local_planner::PoseSE2(1,0,0),0,0.4,3));
  expectPositiveTimes(band);
  EXPECT_DOUBLE_EQ(band.TimeDiff(0),1.25);
  EXPECT_DOUBLE_EQ(band.TimeDiff(1),1.25);
}
}

int main(int argc, char** argv)
{
  testing::InitGoogleTest(&argc,argv);
  return RUN_ALL_TESTS();
}
