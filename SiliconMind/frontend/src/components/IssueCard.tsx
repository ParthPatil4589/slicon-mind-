import React from 'react';

interface IssueCardProps {
  title: string;
  observation: string;
  evidence: string;
}

const IssueCard: React.FC<IssueCardProps> = ({ title, observation, evidence }) => {
  return (
    <div style={{ padding: '20px', border: '1px solid #f44336', borderRadius: '8px', backgroundColor: '#ffebee', marginBottom: '10px' }}>
      <h3 style={{ marginTop: 0 }}>{title}</h3>
      <p><strong>Observation:</strong> {observation}</p>
      <p><strong>Evidence:</strong> {evidence}</p>
    </div>
  );
};

export default IssueCard;
