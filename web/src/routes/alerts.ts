import { Router, Request, Response } from 'express';
import fs from 'fs';
import path from 'path';

const router = Router();

router.get('/', async (req: Request, res: Response) => {
  try {
    const level = req.query.level as string || '';

    const dataDir = path.join(__dirname, '..', '..', '..', 'data');
    const alertData: any[] = [];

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
          const stages = specimen.stages || [];
          for (const stage of stages) {
            if (stage.elapsed_hours && stage.elapsed_hours > 8) {
              alertData.push({
                specimen_id: specimen.specimen_id,
                hospital: hospitalName,
                department: specimen.department || '病理科',
                stage: stage.stage_name,
                stage_code: stage.stage_code,
                current_tat: stage.elapsed_hours,
                threshold: stage.threshold_hours || 8,
                alert_level: stage.elapsed_hours > 24 ? 'critical' : 'warning',
                message: `${stage.stage_name}环节已超时${stage.elapsed_hours.toFixed(1)}小时`
              });
            }
          }
        }
      }
    }

    let filteredAlerts = alertData;
    if (level) {
      filteredAlerts = alertData.filter(a => a.alert_level === level);
    }

    filteredAlerts.sort((a, b) => {
      const priority = { critical: 0, warning: 1, info: 2 };
      return priority[a.alert_level as keyof typeof priority] - priority[b.alert_level as keyof typeof priority];
    });

    res.json({
      success: true,
      data: filteredAlerts.slice(0, 100),
      total: filteredAlerts.length
    });
  } catch (error) {
    res.status(500).json({
      success: false,
      error: error instanceof Error ? error.message : 'Unknown error'
    });
  }
});

export default router;