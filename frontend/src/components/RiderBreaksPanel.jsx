import React, { useState, useEffect } from 'react';
import { Card, Table, Badge, Tooltip, Row, Col, Divider, Typography, Popover, Space, Tag } from 'antd';
import { ClockCircleOutlined, CoffeeOutlined, RestOutlined } from '@ant-design/icons';
import moment from 'moment';

const { Title, Text } = Typography;

/**
 * Component to display rider break and shift information
 */
const RiderBreaksPanel = ({ riders, selectedRider }) => {
  const [riderBreaks, setRiderBreaks] = useState([]);
  const [shiftInfo, setShiftInfo] = useState(null);

  useEffect(() => {
    if (!selectedRider || !riders || !riders[selectedRider]) return;
    
    const rider = riders[selectedRider];
    
    // Extract breaks data
    const breaksData = rider.breaks_taken || [];
    setRiderBreaks(breaksData);
    
    // Extract shift information
    if (rider.shift_start_time && rider.shift_end_time) {
      setShiftInfo({
        shiftStartTime: moment(rider.shift_start_time, 'YYYY-MM-DD HH:mm:ss'),
        shiftEndTime: moment(rider.shift_end_time, 'YYYY-MM-DD HH:mm:ss'),
        shiftPattern: rider.shift_pattern || 'unknown',
        riderType: rider.type || 'unknown',
        shiftHours: rider.shift_hours || 0,
        totalBreakTime: rider.total_break_time ? (rider.total_break_time / 60).toFixed(1) : 0,
        currentStatus: rider.status,
        onBreak: rider.on_break || false
      });
    } else {
      setShiftInfo(null);
    }
  }, [riders, selectedRider]);

  if (!selectedRider || !riders || !riders[selectedRider]) {
    return (
      <Card title="Rider Shift & Breaks">
        <Text type="secondary">Select a rider to view shift and breaks information</Text>
      </Card>
    );
  }

  const columns = [
    {
      title: 'Type',
      dataIndex: 'type',
      key: 'type',
      render: (type) => {
        if (type === 'meal_break') {
          return <Tag icon={<RestOutlined />} color="volcano">Meal Break</Tag>;
        } else {
          return <Tag icon={<CoffeeOutlined />} color="blue">Short Break</Tag>;
        }
      },
    },
    {
      title: 'Start Time',
      dataIndex: 'start_time',
      key: 'start_time',
      render: (time) => moment(time, 'YYYY-MM-DD HH:mm:ss').format('HH:mm:ss'),
    },
    {
      title: 'Duration',
      dataIndex: 'duration',
      key: 'duration',
      render: (duration) => `${(duration / 60).toFixed(1)} min`,
    },
    {
      title: 'End Time',
      dataIndex: 'end_time',
      key: 'end_time',
      render: (time) => time ? moment(time, 'YYYY-MM-DD HH:mm:ss').format('HH:mm:ss') : 'In progress...',
    },
  ];

  const ShiftStatus = ({ shiftInfo }) => {
    if (!shiftInfo) return null;
    
    const currentTime = moment();
    const shiftEndsIn = shiftInfo.shiftEndTime.diff(currentTime, 'minutes');
    
    let statusTag = null;
    
    if (shiftInfo.onBreak) {
      statusTag = <Tag color="volcano" icon={<CoffeeOutlined />}>On Break</Tag>;
    } else if (shiftInfo.currentStatus === 'offline') {
      statusTag = <Tag color="default">Shift Ended</Tag>;
    } else if (shiftEndsIn <= 15) {
      statusTag = <Tag color="warning">Ending Soon</Tag>;
    } else {
      statusTag = <Tag color="success">Active</Tag>;
    }
    
    return statusTag;
  };
  
  return (
    <Card 
      title={
        <span>
          <ClockCircleOutlined /> Rider Shift & Breaks
          {shiftInfo && <ShiftStatus shiftInfo={shiftInfo} style={{ marginLeft: '10px' }} />}
        </span>
      }
    >
      {shiftInfo && (
        <div className="shift-info">
          <Row gutter={[16, 16]}>
            <Col span={12}>
              <Text strong>Rider Type:</Text> <Text>{shiftInfo.riderType.replace('_', ' ').toUpperCase()}</Text>
            </Col>
            <Col span={12}>
              <Text strong>Shift Pattern:</Text> <Text>{shiftInfo.shiftPattern.replace('_', ' ').toUpperCase()}</Text>
            </Col>
            <Col span={12}>
              <Text strong>Shift Start:</Text> <Text>{shiftInfo.shiftStartTime.format('HH:mm:ss')}</Text>
            </Col>
            <Col span={12}>
              <Text strong>Shift End:</Text> <Text>{shiftInfo.shiftEndTime.format('HH:mm:ss')}</Text>
            </Col>
            <Col span={12}>
              <Text strong>Shift Duration:</Text> <Text>{shiftInfo.shiftHours.toFixed(1)} hours</Text>
            </Col>
            <Col span={12}>
              <Text strong>Total Break Time:</Text> <Text>{shiftInfo.totalBreakTime} min</Text>
            </Col>
          </Row>
          
          <Divider orientation="left">Breaks Taken</Divider>
          
          <Table 
            columns={columns} 
            dataSource={riderBreaks}
            rowKey={(record, index) => `break-${index}`}
            pagination={false}
            size="small"
            locale={{ emptyText: 'No breaks taken yet' }}
          />
        </div>
      )}
    </Card>
  );
};

export default RiderBreaksPanel; 