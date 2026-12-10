import React from 'react';
import IssueCard from './IssueCard';
import AnalysisPanel from './AnalysisPanel';

interface DashboardProps {
  data: any;
}

const Dashboard: React.FC<DashboardProps> = ({ data }) => {
  if (!data) return null;

  const issues = data.rule_engine_results || [];

  return (
    <div style={{ display: 'flex', gap: '40px', marginTop: '20px', flexWrap: 'wrap' }}>
      <div style={{ flex: '2 1 400px' }}>
        <h2 style={{ marginBottom: '20px' }}>Detected Issues</h2>
        {issues.length > 0 ? (
          issues.map((issue: any, index: number) => (
            <IssueCard
              key={index}
              title={issue.rule}
              observation={issue.message}
              evidence={issue.evidence}
            />
          ))
        ) : (
          <p>No issues detected at this time.</p>
        )}
      </div>

      <div style={{ flex: '1 1 300px' }}>
        <h2 style={{ marginBottom: '20px' }}>Analysis & Recommendations</h2>
        <AnalysisPanel
          causes={data.root_causes.map((cause: any) => `${cause.cause}: (${cause.confidence * 100}%)`)}
          recommendations={data.recommendations.map((rec: any) => rec.recommendation)}
        />
      </div>
    </div>
  );
};

export default Dashboard;
