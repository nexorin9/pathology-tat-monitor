import { Router, Request, Response } from 'express';
import { spawn } from 'child_process';
import path from 'path';
import fs from 'fs';

const router = Router();

function runPython(scriptPath: string, args: string[] = []): Promise<string> {
  return new Promise((resolve, reject) => {
    const proc = spawn('python', ['-m', scriptPath, ...args], {
      cwd: path.join(__dirname, '..', '..', '..'),
    });

    let stdout = '';
    let stderr = '';

    proc.stdout.on('data', (data) => { stdout += data.toString(); });
    proc.stderr.on('data', (data) => { stderr += data.toString(); });

    proc.on('close', (code) => {
      if (code === 0) {
        resolve(stdout);
      } else {
        reject(new Error(stderr || `Python exited with code ${code}`));
      }
    });

    proc.on('error', (err) => {
      reject(err);
    });
  });
}

router.get('/summary', async (req: Request, res: Response) => {
  try {
    const hospital = req.query.hospital as string || '';
    const date = req.query.date as string || '';

    const args = ['--hospital', hospital, '--date', date];
    const output = await runPython('src.cli.report_generator', args);

    res.json({
      success: true,
      data: { raw_output: output },
      timestamp: new Date().toISOString()
    });
  } catch (error) {
    res.status(500).json({
      success: false,
      error: error instanceof Error ? error.message : 'Unknown error'
    });
  }
});

router.get('/specimens', async (req: Request, res: Response) => {
  try {
    const hospital = req.query.hospital as string || '晨星医院';
    const limit = parseInt(req.query.limit as string) || 50;

    const dataDir = path.join(__dirname, '..', '..', '..', 'data');
    const hospitalMap: Record<string, string> = {
      '晨星医院': 'chenxing',
      '明月医院': 'mingyue',
      '远山医院': 'yuanshan'
    };
    const suffix = hospitalMap[hospital] || 'chenxing';
    const filePath = path.join(dataDir, `specimens_${suffix}.json`);

    if (!fs.existsSync(filePath)) {
      res.status(404).json({ success: false, error: 'Hospital data not found' });
      return;
    }

    const rawData = JSON.parse(fs.readFileSync(filePath, 'utf-8'));
    const specimens = rawData.slice(0, limit).map((s: any) => ({
      specimen_id: s.specimen_id,
      patient_id: s.patient_id,
      hospital: s.hospital,
      department: s.department || '病理科',
      status: s.status || 'processing',
      created_at: s.sampling_time
    }));

    res.json({
      success: true,
      data: specimens,
      total: rawData.length
    });
  } catch (error) {
    res.status(500).json({
      success: false,
      error: error instanceof Error ? error.message : 'Unknown error'
    });
  }
});

router.get('/specimen/:id', async (req: Request, res: Response) => {
  try {
    const specimenId = req.params.id;

    const dataDir = path.join(__dirname, '..', '..', '..', 'data');
    const files = ['specimens_chenxing.json', 'specimens_mingyue.json', 'specimens_yuanshan.json'];

    let specimen = null;
    for (const file of files) {
      const filePath = path.join(dataDir, file);
      if (fs.existsSync(filePath)) {
        const data = JSON.parse(fs.readFileSync(filePath, 'utf-8'));
        specimen = data.find((s: any) => s.specimen_id === specimenId);
        if (specimen) break;
      }
    }

    if (!specimen) {
      res.status(404).json({ success: false, error: 'Specimen not found' });
      return;
    }

    res.json({
      success: true,
      data: specimen
    });
  } catch (error) {
    res.status(500).json({
      success: false,
      error: error instanceof Error ? error.message : 'Unknown error'
    });
  }
});

router.post('/query', async (req: Request, res: Response) => {
  try {
    const { specimen_id, patient_id, date_range } = req.body;

    if (specimen_id) {
      return res.json({
        success: true,
        query_type: 'specimen_id',
        data: { specimen_id }
      });
    }

    if (patient_id) {
      return res.json({
        success: true,
        query_type: 'patient_id',
        data: { patient_id }
      });
    }

    if (date_range) {
      return res.json({
        success: true,
        query_type: 'date_range',
        data: { date_range }
      });
    }

    res.status(400).json({ success: false, error: 'Missing query parameter' });
  } catch (error) {
    res.status(500).json({
      success: false,
      error: error instanceof Error ? error.message : 'Unknown error'
    });
  }
});

export default router;