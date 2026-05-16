import { Router, Request, Response } from 'express';
import fs from 'fs';
import path from 'path';
import { spawn } from 'child_process';

const router = Router();

router.get('/', async (req: Request, res: Response) => {
  try {
    const format = (req.query.format as string) || 'csv';
    const outputFile = `export_${Date.now()}.${format}`;

    // Run Python CLI export command
    const outputPath = path.join(__dirname, '..', '..', '..', outputFile);

    const { exec } = await import('child_process');

    const pythonCmd = `python -m src.cli export --format ${format} --output ${outputPath}`;

    exec(pythonCmd, { cwd: path.join(__dirname, '..', '..', '..') }, (error: any, stdout: any, stderr: any) => {
      if (error) {
        res.status(500).json({ success: false, error: error.message });
        return;
      }

      // Send file to client then delete it
      if (fs.existsSync(outputPath)) {
        const fileContent = fs.readFileSync(outputPath, 'utf-8');

        if (format === 'csv') {
          res.header('Content-Type', 'text/csv');
        } else if (format === 'json') {
          res.header('Content-Type', 'application/json');
        } else if (format === 'markdown') {
          res.header('Content-Type', 'text/markdown');
        }

        res.attachment(outputFile);
        res.send(fileContent);

        // Clean up temp file
        try {
          fs.unlinkSync(outputPath);
        } catch (e) {
          // ignore cleanup error
        }
      } else {
        res.status(500).json({ success: false, error: 'Export file not created' });
      }
    });
  } catch (error) {
    res.status(500).json({
      success: false,
      error: error instanceof Error ? error.message : 'Unknown error'
    });
  }
});

export default router;