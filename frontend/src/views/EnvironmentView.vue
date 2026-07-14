<template>
  <div class="environment-container">
    <el-row :gutter="20">
      <el-col :span="12">
        <el-card>
          <template #header>
            <div class="card-header">
              <span>系统环境信息</span>
              <el-button type="primary" @click="detectEnvironment" :loading="detecting">
                <el-icon><Refresh /></el-icon>
                重新检测
              </el-button>
            </div>
          </template>

          <el-descriptions :column="1" border v-if="envInfo">
            <el-descriptions-item label="操作系统">
              {{ envInfo.os_type }} {{ envInfo.os_version }}
            </el-descriptions-item>
            <el-descriptions-item label="主机名">
              {{ envInfo.hostname }}
            </el-descriptions-item>
            <el-descriptions-item label="IP地址">
              {{ envInfo.ip_address }}
            </el-descriptions-item>
            <el-descriptions-item label="Oracle客户端">
              <el-tag :type="envInfo.oracle_client_installed ? 'success' : 'danger'">
                {{ envInfo.oracle_client_installed ? '已安装' : '未安装' }}
              </el-tag>
              <span v-if="envInfo.oracle_client_version" style="margin-left: 10px;">
                {{ envInfo.oracle_client_version }}
              </span>
            </el-descriptions-item>
            <el-descriptions-item label="Docker">
              <el-tag :type="envInfo.docker_installed ? 'success' : 'danger'">
                {{ envInfo.docker_installed ? '已安装' : '未安装' }}
              </el-tag>
              <span v-if="envInfo.docker_version" style="margin-left: 10px;">
                {{ envInfo.docker_version }}
              </span>
            </el-descriptions-item>
          </el-descriptions>
          
          <el-empty v-else description="点击检测按钮获取环境信息" />
        </el-card>
      </el-col>

      <el-col :span="12">
        <el-card>
          <template #header>
            <span>Oracle连接测试</span>
          </template>

          <el-form :model="connectionForm" label-width="100px">
            <el-form-item label="主机地址">
              <el-input v-model="connectionForm.host" placeholder="请输入Oracle主机IP" />
            </el-form-item>
            <el-form-item label="端口">
              <el-input-number v-model="connectionForm.port" :min="1" :max="65535" />
            </el-form-item>
            <el-form-item label="SID">
              <el-input v-model="connectionForm.sid" placeholder="请输入SID" />
            </el-form-item>
            <el-form-item label="用户名">
              <el-input v-model="connectionForm.username" placeholder="请输入用户名" />
            </el-form-item>
            <el-form-item label="密码">
              <el-input v-model="connectionForm.password" type="password" show-password />
            </el-form-item>
            <el-form-item>
              <el-button type="primary" @click="testConnection" :loading="testing">
                测试连接
              </el-button>
            </el-form-item>
          </el-form>

          <div v-if="connectionResult" class="connection-result">
            <el-alert
              :type="connectionResult.success ? 'success' : 'error'"
              :title="connectionResult.success ? '连接成功' : '连接失败'"
              show-icon
            >
              <template #default>
                <div v-if="connectionResult.success">
                  <p><strong>数据库版本:</strong> {{ connectionResult.db_version }}</p>
                  <p v-if="connectionResult.db_info">
                    <strong>实例名:</strong> {{ connectionResult.db_info.instance_name }}<br/>
                    <strong>数据库名:</strong> {{ connectionResult.db_info.database_name }}<br/>
                    <strong>表空间:</strong> {{ connectionResult.db_info.tablespaces?.join(', ') }}
                  </p>
                </div>
                <div v-else>
                  {{ connectionResult.error }}
                </div>
              </template>
            </el-alert>
          </div>
          
          <div v-if="connectionResult?.success" style="margin-top: 16px;">
            <el-button type="warning" @click="checkDbSpace" :loading="checkingSpace">
              检查数据库空间
            </el-button>
            <div v-if="dbSpaceInfo" class="space-info">
              <el-progress 
                :percentage="dbSpaceInfo.usage_percent" 
                :color="dbSpaceInfo.usage_percent > 90 ? '#f56c6c' : dbSpaceInfo.usage_percent > 70 ? '#e6a23c' : '#67c23a'"
                :format="(p) => `${p}%`"
              />
              <p>已用: {{ dbSpaceInfo.used_gb }} GB / 11 GB (限制)</p>
              <p>剩余: {{ dbSpaceInfo.free_gb }} GB</p>
              <el-collapse v-if="dbSpaceInfo.tablespaces?.length">
                <el-collapse-item title="各表空间详情">
                  <el-table :data="dbSpaceInfo.tablespaces" size="small" max-height="200">
                    <el-table-column prop="name" label="表空间" />
                    <el-table-column prop="size_mb" label="大小(MB)" width="100" />
                  </el-table>
                </el-collapse-item>
              </el-collapse>
            </div>
          </div>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import axios from 'axios'

const detecting = ref(false)
const testing = ref(false)
const checkingSpace = ref(false)
const envInfo = ref(null)
const connectionResult = ref(null)
const dbSpaceInfo = ref(null)

const connectionForm = ref({
  host: 'localhost',
  port: 1521,
  sid: 'orcl',
  username: 'sys',
  password: ''
})

// 检测环境
const detectEnvironment = async () => {
  detecting.value = true
  try {
    const response = await axios.get('/api/environment/detect')
    envInfo.value = response.data
    ElMessage.success('环境检测完成')
  } catch (error) {
    ElMessage.error('环境检测失败')
  } finally {
    detecting.value = false
  }
}

// 测试连接
const testConnection = async () => {
  testing.value = true
  connectionResult.value = null
  
  try {
    const response = await axios.post('/api/environment/test-connection', connectionForm.value)
    connectionResult.value = response.data
    
    if (response.data.success) {
      ElMessage.success('连接成功')
    }
  } catch (error) {
    connectionResult.value = {
      success: false,
      error: error.response?.data?.detail || '连接失败'
    }
  } finally {
    testing.value = false
  }
}

// 检查数据库空间
const checkDbSpace = async () => {
  checkingSpace.value = true
  try {
    const response = await axios.post('/api/environment/check-db-space', connectionForm.value)
    dbSpaceInfo.value = response.data
  } catch (error) {
    ElMessage.error('检查数据库空间失败: ' + (error.response?.data?.detail || error.message))
  } finally {
    checkingSpace.value = false
  }
}

onMounted(() => {
  detectEnvironment()
})
</script>

<style scoped>
.environment-container {
  padding: 20px;
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.connection-result {
  margin-top: 20px;
}
</style>
