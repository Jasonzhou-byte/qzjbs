<template>
  <div class="history-container">
    <el-card>
      <template #header>
        <div class="card-header">
          <span>部署历史记录</span>
          <el-button type="primary" @click="fetchHistory">
            <el-icon><Refresh /></el-icon>
            刷新
          </el-button>
        </div>
      </template>

      <el-table :data="historyList" style="width: 100%" v-loading="loading">
        <el-table-column prop="deploy_id" label="部署ID" width="280" show-overflow-tooltip />
        <el-table-column prop="version" label="版本" width="80">
          <template #default="{ row }">
            <el-tag>{{ row.version }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="access_party_name" label="接入方" width="150" />
        <el-table-column prop="db_host" label="数据库地址" width="150" />
        <el-table-column prop="business_user" label="业务库用户" width="150" />
        <el-table-column prop="status" label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="getStatusType(row.status)">
              {{ getStatusText(row.status) }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="started_at" label="开始时间" width="180" />
        <el-table-column prop="total_elapsed" label="总用时" width="100" />
        <el-table-column label="操作" width="280" fixed="right">
          <template #default="{ row }">
            <el-button size="small" @click="viewDetail(row)">详情</el-button>
            <el-button size="small" type="success" @click="viewReport(row)">报告</el-button>
            <el-button size="small" type="danger" @click="handleDelete(row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 详情对话框 -->
    <el-dialog v-model="detailVisible" title="部署详情" width="800px">
      <div v-if="selectedDeployment">
        <el-descriptions :column="2" border>
          <el-descriptions-item label="部署ID">{{ selectedDeployment.deploy_id }}</el-descriptions-item>
          <el-descriptions-item label="版本">{{ selectedDeployment.version }}</el-descriptions-item>
          <el-descriptions-item label="接入方名称">{{ selectedDeployment.access_party_name }}</el-descriptions-item>
          <el-descriptions-item label="域代码">{{ selectedDeployment.access_party_code }}</el-descriptions-item>
          <el-descriptions-item label="数据库地址">{{ selectedDeployment.db_host }}:{{ selectedDeployment.db_port }}/{{ selectedDeployment.db_sid }}</el-descriptions-item>
          <el-descriptions-item label="状态">
            <el-tag :type="getStatusType(selectedDeployment.status)">
              {{ getStatusText(selectedDeployment.status) }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="业务库用户">{{ selectedDeployment.business_user }}</el-descriptions-item>
          <el-descriptions-item label="校验库用户">{{ selectedDeployment.qc_user }}</el-descriptions-item>
          <el-descriptions-item label="同义词用户">{{ selectedDeployment.synonym_user }}</el-descriptions-item>
          <el-descriptions-item label="开始时间">{{ selectedDeployment.started_at }}</el-descriptions-item>
          <el-descriptions-item label="总用时">{{ selectedDeployment.total_elapsed || '-' }}</el-descriptions-item>
        </el-descriptions>

        <el-divider>执行日志</el-divider>
        
        <el-timeline v-if="deployLogs.length > 0">
          <el-timeline-item
            v-for="log in deployLogs"
            :key="log.id"
            :timestamp="log.executed_at"
            :type="log.status === 'success' ? 'success' : 'danger'"
          >
            <h4>步骤{{ log.step_number }}: {{ log.step_name }}</h4>
            <p>{{ log.message }}</p>
            <el-collapse v-if="log.sql_executed">
              <el-collapse-item title="执行的SQL">
                <pre>{{ log.sql_executed }}</pre>
              </el-collapse-item>
            </el-collapse>
          </el-timeline-item>
        </el-timeline>
        <el-empty v-else description="暂无日志" />
      </div>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import axios from 'axios'

const loading = ref(false)
const historyList = ref([])
const detailVisible = ref(false)
const selectedDeployment = ref(null)
const deployLogs = ref([])

// 获取历史列表
const fetchHistory = async () => {
  loading.value = true
  try {
    const response = await axios.get('/api/history/list')
    historyList.value = response.data
  } catch (error) {
    ElMessage.error('获取历史记录失败')
  } finally {
    loading.value = false
  }
}

// 查看详情
const viewDetail = async (row) => {
  selectedDeployment.value = row
  detailVisible.value = true
  
  try {
    const response = await axios.get(`/api/history/${row.deploy_id}/logs`)
    deployLogs.value = response.data
  } catch (error) {
    ElMessage.error('获取日志失败')
  }
}

// 查看报告
const viewReport = (row) => {
  window.open(`/api/deploy/report/${row.deploy_id}`, '_blank')
}

// 删除记录
const handleDelete = async (row) => {
  try {
    await ElMessageBox.confirm('确定要删除这条部署记录吗？', '确认删除', {
      type: 'warning'
    })
    
    await axios.delete(`/api/history/${row.deploy_id}`)
    ElMessage.success('删除成功')
    fetchHistory()
  } catch (error) {
    if (error !== 'cancel') {
      ElMessage.error('删除失败')
    }
  }
}

// 状态类型
const getStatusType = (status) => {
  const map = {
    pending: 'info',
    running: 'warning',
    completed: 'success',
    failed: 'danger',
    rolled_back: 'info'
  }
  return map[status] || 'info'
}

// 状态文本
const getStatusText = (status) => {
  const map = {
    pending: '待执行',
    running: '执行中',
    completed: '已完成',
    failed: '失败',
    rolled_back: '已回滚'
  }
  return map[status] || status
}

onMounted(() => {
  fetchHistory()
})
</script>

<style scoped>
.history-container {
  padding: 20px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

pre {
  background-color: #f5f5f5;
  padding: 10px;
  border-radius: 4px;
  overflow-x: auto;
  font-size: 12px;
}
</style>
