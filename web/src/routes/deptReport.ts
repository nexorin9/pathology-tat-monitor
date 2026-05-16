import { Router, Request, Response } from 'express';
import fs from 'fs';
import path from 'path';

const router = Router();

router.get('/', async (req: Request, res: Response) => {
  try {
    const dept = req.query.dept as string || '病理科';

    const dataDir = path.join(__dirname, '..', '..', '..', 'data');

    const deptReport = {
      department: dept,
      generated_at: new Date().toISOString(),
      summary: {
        total_specimens: 0,
        overdue_count: 0,
        warning_count: 0,
        normal_count: 0
      },
      issues: [] as any[],
      recommendations: [] as any[]
    };

    const hospitalMap: Record<string, string> = {
      '晨星医院': 'chenxing',
      '明月医院': 'mingyue',
      '远山医院': 'yuanshan'
    };

    for (const [hospitalName, suffix] of Object.entries(hospitalMap)) {
      const specimensFile = path.join(dataDir, `specimens_${suffix}.json`);
      if (fs.existsSync(specimensFile)) {
        const specimens = JSON.parse(fs.readFileSync(specimensFile, 'utf-8'));

        for (const specimen of specimens) {
          if (specimen.department !== dept && dept !== '病理科') continue;

          deptReport.summary.total_specimens++;

          const stages = specimen.stages || [];
          let hasOverdue = false;
          let hasWarning = false;

          for (const stage of stages) {
            if (stage.elapsed_hours) {
              if (stage.elapsed_hours > 8) {
                hasOverdue = true;
                deptReport.issues.push({
                  specimen_id: specimen.specimen_id,
                  hospital: hospitalName,
                  stage: stage.stage_name,
                  issue: `${stage.stage_name}环节超时${stage.elapsed_hours.toFixed(1)}小时`
                });
              } else if (stage.elapsed_hours > 6) {
                hasWarning = true;
              }
            }
          }

          if (hasOverdue) deptReport.summary.overdue_count++;
          else if (hasWarning) deptReport.summary.warning_count++;
          else deptReport.summary.normal_count++;
        }
      }
    }

    if (deptReport.summary.overdue_count > 5) {
      deptReport.recommendations.push({
        priority: 'high',
        category: 'equipment',
        issue: '多环节批量超时，可能存在设备故障或人员短缺',
        checks: ['检查脱水机运行状态', '核查病理科排班表', '确认标本流转记录']
      });
    }

    if (deptReport.summary.warning_count > deptReport.summary.normal_count) {
      deptReport.recommendations.push({
        priority: 'medium',
        category: 'process',
        issue: '警告状态标本比例偏高，整体流程存在瓶颈',
        checks: ['分析各环节平均耗时', '识别瓶颈环节', '优化工作流程']
      });
    }

    if (deptReport.issues.length === 0) {
      deptReport.recommendations.push({
        priority: 'info',
        category: 'status',
        issue: '当前无超时标本，科室运行正常',
        checks: ['继续保持当前工作状态']
      });
    }

    res.json({
      success: true,
      data: deptReport
    });
  } catch (error) {
    res.status(500).json({
      success: false,
      error: error instanceof Error ? error.message : 'Unknown error'
    });
  }
});

export default router;