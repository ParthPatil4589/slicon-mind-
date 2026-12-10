import React from 'react';

interface AnalysisPanelProps {
  causes: string[];
  recommendations: string[];
}

const AnalysisPanel: React.FC<AnalysisPanelProps> = ({ causes, recommendations }) => {
  return (
    <div className="bg-card p-6 border border-border rounded-md">
      <h3 className="text-lg font-semibold mb-4">Root Cause Analysis</h3>
      <div className="space-y-2 mb-6">
        <p className="text-sm text-gray-400 mb-2">Identified Factors:</p>
        <ul className="list-disc list-inside text-sm space-y-1">
          {causes.map((cause, index) => (
            <li key={index} className="text-gray-300">{cause}</li>
          ))}
        </ul>
      </div>
      <h3 className="text-lg font-semibold mb-4">Recommended Solutions</h3>
      <ol className="list-decimal list-inside text-sm space-y-2">
        {recommendations.map((rec, index) => (
          <li key={index} className="text-gray-300">{rec}</li>
        ))}
      </ol>
    </div>
  );
};

export default AnalysisPanel;
