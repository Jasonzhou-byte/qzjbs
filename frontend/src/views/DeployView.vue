<template>
  <div class="deploy-container">
    <el-steps :active="currentStep" finish-status="success" align-center>
      <el-step title="数据库连接" description="配置并测试连接" />
      <el-step title="部署参数" description="填写接入方信息" />
      <el-step title="执行部署" description="自动部署流程" />
      <el-step title="完成" description="部署完成" />
    </el-steps>

    <div class="step-content">
      <!-- 步骤1：数据库连接 -->
      <div v-if="currentStep === 0" class="step-panel">
        <el-card>
          <template #header>
            <div class="card-header">
              <span>Oracle数据库连接</span>
              <el-button type="primary" @click="testConnection" :loading="testing">测试连接</el-button>
            </div>
          </template>
          <el-form :model="conn" label-width="120px">
            <el-form-item label="数据库主机">
              <el-input v-model="conn.host" placeholder="如 127.0.0.1" />
            </el-form-item>
            <el-form-item label="端口号">
              <el-input-number v-model="conn.port" :min="1" :max="65535" />
            </el-form-item>
            <el-form-item label="SID/服务名">
              <el-input v-model="conn.sid" placeholder="如 qhdb" />
            </el-form-item>
            <el-form-item label="SYS密码">
              <el-input v-model="conn.password" type="password" show-password />
            </el-form-item>
          </el-form>
          <div v-if="connResult" style="margin-top:16px">
            <el-alert :type="connResult.success?'success':'error'" :title="connResult.success?'连接成功':'连接失败'"
              :description="connResult.success?connResult.db_version:connResult.error" show-icon />
          </div>
        </el-card>
        <div class="step-actions">
          <el-button type="primary" @click="nextStep" :disabled="!connResult?.success">下一步</el-button>
        </div>
      </div>

      <!-- 步骤2：部署参数 -->
      <div v-if="currentStep === 1" class="step-panel">
        <el-card>
          <template #header><span>部署配置</span></template>
          <el-form :model="form" label-width="140px">
            <el-divider content-position="left">基本信息</el-divider>
            <el-form-item label="前置机版本">
              <el-select v-model="form.version" @change="onVersionChange">
                <el-option label="1.0版" value="1.0" />
                <el-option label="2.0版" value="2.0" />
                <el-option label="3.0版" value="3.0" />
              </el-select>
            </el-form-item>
            <el-form-item label="接入方名称">
              <el-input v-model="form.access_party_name" placeholder="如：宿松县人民医院" />
            </el-form-item>
            <el-form-item label="接入方域代码">
              <el-input v-model="form.access_party_code" placeholder="由平台自动生成" />
            </el-form-item>

            <el-divider content-position="left">用户配置</el-divider>
            <el-form-item label="业务库用户名">
              <el-input v-model="form.business_user" placeholder="如 di_interface_ssxrmyy" />
            </el-form-item>
            <el-form-item label="业务库密码">
              <el-input v-model="form.business_password" type="password" show-password />
            </el-form-item>
            <el-form-item label="校验库用户名">
              <el-input v-model="form.qc_user" placeholder="如 di_qc_ssxrmyy" />
            </el-form-item>
            <el-form-item label="校验库密码">
              <el-input v-model="form.qc_password" type="password" show-password />
            </el-form-item>
            <el-form-item label="同义词用户名">
              <el-input v-model="form.synonym_user" placeholder="如 di_interface_ssxrmyys（可留空跳过）" />
            </el-form-item>
            <el-form-item label="同义词密码" v-if="form.synonym_user">
              <el-input v-model="form.synonym_password" type="password" show-password />
            </el-form-item>

            <el-divider content-position="left">文件路径（从全局配置自动读取，可临时修改）</el-divider>
            <el-form-item label="操作系统">
              <el-radio-group v-model="form.os_type" @change="onOsChange">
                <el-radio label="Linux">Linux</el-radio>
                <el-radio label="Windows">Windows</el-radio>
              </el-radio-group>
            </el-form-item>
            <el-form-item label="Dump文件目录">
              <el-input v-model="form.dump_dir" />
              <div class="form-tip">存放DI_*.DUMP文件的目录路径</div>
            </el-form-item>
            <el-form-item label="表空间文件目录">
              <el-input v-model="form.tablespace_path" />
              <div class="form-tip">Oracle数据文件存放目录</div>
            </el-form-item>

            <el-divider content-position="left">Dump文件名（根据版本自动生成，可修改）</el-divider>
            <el-form-item label="业务库Dump">
              <el-input v-model="form.dump_file_interface" />
            </el-form-item>
            <el-form-item label="校验库Dump">
              <el-input v-model="form.dump_file_qc" />
            </el-form-item>
            <el-form-item label="校验基础数据">
              <el-input v-model="form.dump_file_qc_tables" />
            </el-form-item>
          </el-form>
        </el-card>
        <div class="step-actions">
          <el-button @click="prevStep">上一步</el-button>
          <el-button type="primary" @click="nextStep">下一步</el-button>
        </div>
      </div>

      <!-- 步骤3：执行部署 -->
      <div v-if="currentStep === 2" class="step-panel">
        <el-card>
          <template #header>
            <div class="card-header">
              <span>部署进度</span>
              <el-tag :type="statusTagType">{{ statusText }}</el-tag>
            </div>
          </template>
          <el-progress :percentage="progress" :status="progressStatus" />
          <div class="deploy-steps">
            <div v-for="s in steps" :key="s.number" class="deploy-step-item"
              :class="{active:s.number===currentDeployStep, completed:s.completed, failed:s.failed}">
              <div class="step-number">{{ s.number }}</div>
              <div class="step-info">
                <div class="step-name">{{ s.name }}</div>
                <div class="step-message" v-if="s.message">{{ s.message }}</div>
                <div class="step-time" v-if="s.startTime || s.elapsed">
                  <span v-if="s.startTime">开始: {{ s.startTime }}</span>
                  <span v-if="s.elapsed" style="margin-left:12px">用时: {{ s.elapsed }}</span>
                </div>
                <!-- 展开显示SQL详情 -->
                <div v-if="(s.completed || s.failed) && s.sql" class="step-sql-detail">
                  <el-collapse>
                    <el-collapse-item title="执行详情">
                      <pre class="sql-block">{{ s.sql }}</pre>
                      <div v-if="s.error" class="error-block">
                        <div class="error-title">错误信息：</div>
                        <pre class="error-text">{{ s.error }}</pre>
                      </div>
                    </el-collapse-item>
                  </el-collapse>
                </div>
              </div>
              <div class="step-status">
                <el-icon v-if="s.completed" class="success"><CircleCheck /></el-icon>
                <el-icon v-if="s.failed" class="failed"><CircleClose /></el-icon>
                <el-icon v-if="s.number===currentDeployStep&&!s.completed&&!s.failed" class="loading"><Loading /></el-icon>
              </div>
            </div>
          </div>
          <el-collapse v-if="logs.length">
            <el-collapse-item title="执行日志">
              <div class="log-container">
                <div v-for="(l,i) in logs" :key="i" class="log-item">
                  <span class="log-time">{{ l.time }}</span>
                  <span :class="['log-msg',l.ok?'success':'error']">{{ l.msg }}</span>
                </div>
              </div>
            </el-collapse-item>
          </el-collapse>
        </el-card>
        <!-- 部署完成摘要 -->
        <el-card v-if="done" style="margin-top:16px">
          <template #header>
            <div class="card-header">
              <span>部署结果摘要</span>
              <el-tag :type="allSuccess ? 'success' : 'warning'">{{ allSuccess ? '全部成功' : '部分成功' }}</el-tag>
            </div>
          </template>
          <el-descriptions :column="2" border size="small">
            <el-descriptions-item label="总用时">{{ totalTime }}</el-descriptions-item>
            <el-descriptions-item label="完成步骤">{{ completedCount }}/{{ steps.length }}</el-descriptions-item>
            <el-descriptions-item label="业务库">{{ deploySummary.bizUser }}</el-descriptions-item>
            <el-descriptions-item label="校验库">{{ deploySummary.qcUser }}</el-descriptions-item>
            <el-descriptions-item label="同义词用户">{{ deploySummary.synUser || '无' }}</el-descriptions-item>
            <el-descriptions-item label="数据库">{{ deploySummary.dbHost }}:{{ deploySummary.dbPort }}/{{ deploySummary.dbSid }}</el-descriptions-item>
          </el-descriptions>
          <div style="margin-top:12px">
            <div v-for="s in steps" :key="s.number" class="summary-item">
              <el-icon v-if="s.completed" style="color:#52c41a"><CircleCheck /></el-icon>
              <el-icon v-if="s.failed" style="color:#ff4d4f"><CircleClose /></el-icon>
              <span style="margin-left:8px">{{ s.name }}: {{ s.message }}</span>
              <span v-if="s.elapsed" style="color:#999;margin-left:8px">({{ s.elapsed }})</span>
            </div>
          </div>
          <el-collapse style="margin-top:12px">
            <el-collapse-item title="完整执行日志">
              <div class="log-container">
                <div v-for="(l,i) in logs" :key="i" class="log-item">
                  <span class="log-time">{{ l.time }}</span>
                  <span :class="['log-msg',l.ok?'success':'error']">{{ l.msg }}</span>
                </div>
              </div>
            </el-collapse-item>
          </el-collapse>
        </el-card>
        <div class="step-actions">
          <el-button @click="prevStep" :disabled="deploying">上一步</el-button>
          <el-button type="primary" @click="startDeploy" :loading="deploying" :disabled="done">
            {{ deploying?'部署中...':'开始部署' }}
          </el-button>
          <el-button v-if="done" type="success" @click="nextStep">完成</el-button>
        </div>
      </div>

      <!-- 步骤4：完成 -->
      <div v-if="currentStep === 3" class="step-panel">
        <el-result :icon="allSuccess ? 'success' : 'warning'" :title="allSuccess ? '部署完成' : '部署完成（部分警告）'" :sub-title="`总用时: ${totalTime}, 完成 ${completedCount}/${steps.length} 步`">
          <template #extra>
            <el-button type="primary" @click="resetAll">重新部署</el-button>
            <el-button type="success" @click="downloadReport">下载部署报告</el-button>
            <el-button @click="$router.push('/history')">查看历史</el-button>
          </template>
        </el-result>
      </div>
    </div>

    <!-- 确认对话框 -->
    <el-dialog v-model="confirmDialog.visible" title="确认操作" width="400px" :close-on-click-modal="false" :close-on-press-escape="false" :show-close="false">
      <div style="display:flex;align-items:center;gap:12px">
        <el-icon style="font-size:24px;color:#e6a23c"><Warning /></el-icon>
        <span>{{ confirmDialog.message }}</span>
      </div>
      <template #footer>
        <el-button v-if="confirmDialog.options.includes('skip')" @click="handleConfirm('skip')">跳过</el-button>
        <el-button v-if="confirmDialog.options.includes('overwrite')" type="primary" @click="handleConfirm('overwrite')">覆盖导入</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { ElMessage } from 'element-plus'
import axios from 'axios'

const currentStep = ref(0)
const testing = ref(false)
const deploying = ref(false)
const done = ref(false)
const doneMessageShown = ref(false)
const connResult = ref(null)
const currentDeployStep = ref(0)

// 确认对话框状态
const confirmDialog = ref({
  visible: false,
  message: '',
  options: [],
  deployId: ''
})
const logs = ref([])
const globalConfig = ref(null)
let ws = null

const conn = ref({ host: 'localhost', port: 1521, sid: 'qhdb', password: 'jqkj5350880' })

const form = ref({
  version: '2.0', access_party_name: '', access_party_code: '',
  business_user: 'di_interface_', business_password: '',
  qc_user: 'di_qc_', qc_password: '',
  synonym_user: '', synonym_password: '',
  os_type: 'Linux', tablespace_path: '', dump_dir: '',
  domain_code: '', domain_name: '',
  dump_file_interface: '', dump_file_qc: '', dump_file_qc_tables: ''
})

const steps = ref([
  { number: 3, name: '创建db_dump目录', completed: false, failed: false, message: '', sql: '', error: '', startTime: '', elapsed: '' },
  { number: 4, name: '创建用户和表空间', completed: false, failed: false, message: '', sql: '', error: '', startTime: '', elapsed: '' },
  { number: 5, name: '数据库配置修改', completed: false, failed: false, message: '', sql: '', error: '', startTime: '', elapsed: '' },
  { number: 6, name: '导入库结构', completed: false, failed: false, message: '', sql: '', error: '', startTime: '', elapsed: '' },
  { number: 7, name: '创建同义词', completed: false, failed: false, message: '', sql: '', error: '', startTime: '', elapsed: '' },
  { number: 8, name: '回收权限', completed: false, failed: false, message: '', sql: '', error: '', startTime: '', elapsed: '' },
  { number: 9, name: '设置默认值', completed: false, failed: false, message: '', sql: '', error: '', startTime: '', elapsed: '' },
  { number: 10, name: '重新编译存过', completed: false, failed: false, message: '', sql: '', error: '', startTime: '', elapsed: '' },
  { number: 12, name: '解锁表统计信息', completed: false, failed: false, message: '', sql: '', error: '', startTime: '', elapsed: '' }
])

const progress = computed(() => {
  if (done.value) return 100
  const stepIndex = steps.value.findIndex(s => s.number === currentDeployStep.value)
  if (stepIndex < 0) return 0
  return Math.round((stepIndex + 1) / steps.value.length * 100)
})
const progressStatus = computed(() => done.value ? (steps.value.some(s=>s.failed) ? 'exception' : 'success') : '')
const statusTagType = computed(() => deploying.value?'warning':done.value?'success':steps.value.some(s=>s.failed)?'danger':'info')
const statusText = computed(() => deploying.value?'部署中':done.value?'已完成':steps.value.some(s=>s.failed)?'失败':'待执行')

// 部署摘要相关
const allSuccess = computed(() => steps.value.every(s => s.completed || (!s.completed && !s.failed)))
const completedCount = computed(() => steps.value.filter(s => s.completed).length)
const totalTime = computed(() => {
  const times = steps.value.filter(s => s.elapsed).map(s => {
    const m = s.elapsed.match(/(\d+)分(\d+)秒/)
    if (m) return parseInt(m[1]) * 60 + parseInt(m[2])
    const s2 = s.elapsed.match(/(\d+)秒/)
    return s2 ? parseInt(s2[1]) : 0
  })
  const total = times.reduce((a, b) => a + b, 0)
  const mins = Math.floor(total / 60)
  const secs = total % 60
  return mins > 0 ? `${mins}分${secs}秒` : `${secs}秒`
})
const deploySummary = computed(() => ({
  bizUser: form.value.business_user,
  qcUser: form.value.qc_user,
  synUser: form.value.synonym_user,
  dbHost: conn.value.host,
  dbPort: conn.value.port,
  dbSid: conn.value.sid
}))

// 加载全局配置
onMounted(async () => {
  try {
    const res = await axios.get('/api/settings/')
    globalConfig.value = res.data
    fillFromConfig()
  } catch (e) { /* ignore */ }

  // 获取版本默认dump文件名
  onVersionChange(form.value.version)
})

const fillFromConfig = () => {
  if (!globalConfig.value) return
  const cfg = globalConfig.value
  conn.value.port = cfg.oracle?.default_port || 1521
  conn.value.sid = cfg.oracle?.default_sid || 'qhdb'
  conn.value.password = cfg.oracle?.default_sys_password || ''
  onOsChange(form.value.os_type)
}

const onOsChange = (os) => {
  if (!globalConfig.value) return
  const p = globalConfig.value.paths
  const ssh = globalConfig.value.ssh || {}
  const sshEnabled = ssh.enabled && ssh.host
  
  if (os === 'Linux' || sshEnabled) {
    // Linux模式或SSH模式都使用Linux路径
    form.value.dump_dir = p.dump_dir_linux || '/home/a/oracle-data/dump'
    form.value.tablespace_path = p.tablespace_dir_linux || '/u01/app/oracle/oradata/XE'
  } else {
    form.value.dump_dir = p.dump_dir_windows || 'E:\\PHIMP\\dump'
    form.value.tablespace_path = p.tablespace_dir_windows || 'E:\\app\\Administrator\\oradata\\orcl'
  }
}

const onVersionChange = async (ver) => {
  try {
    const res = await axios.get(`/api/deploy/version-defaults/${ver}`)
    const d = res.data
    form.value.dump_file_interface = d.dump_interface
    form.value.dump_file_qc = d.dump_qc
    form.value.dump_file_qc_tables = d.dump_qc_tables
  } catch (e) { /* ignore */ }
}

const testConnection = async () => {
  testing.value = true; connResult.value = null
  try {
    const res = await axios.post('/api/environment/test-connection', conn.value)
    connResult.value = res.data
    if (res.data.success) ElMessage.success('连接成功')
  } catch (e) {
    connResult.value = { success: false, error: e.response?.data?.detail || '连接失败' }
  } finally { testing.value = false }
}

let pollTimer = null

const startDeploy = async () => {
  deploying.value = true; done.value = false; doneMessageShown.value = false; logs.value = []
  // 重置步骤状态
  steps.value.forEach(s => { s.completed = false; s.failed = false; s.message = ''; s.sql = ''; s.error = ''; s.startTime = ''; s.elapsed = '' })
  try {
    const data = { ...form.value, db_host: conn.value.host, db_port: conn.value.port, db_sid: conn.value.sid, sys_password: conn.value.password }
    const res = await axios.post('/api/deploy/start', data)
    const deployId = res.data.deploy_id
    currentDeployId.value = deployId
    connectWS(deployId)
    // 启动轮询兜底
    startPolling(deployId)
  } catch (e) {
    ElMessage.error('启动失败: ' + (e.response?.data?.detail || e.message))
    deploying.value = false
  }
}

const startPolling = (deployId) => {
  if (pollTimer) clearInterval(pollTimer)
  pollTimer = setInterval(async () => {
    try {
      const res = await axios.get(`/api/deploy/status/${deployId}`)
      const data = res.data
      
      // 更新当前正在执行的步骤
      if (data.current_step) {
        currentDeployStep.value = data.current_step
        // 标记当前步骤为"正在执行"
        steps.value.forEach(s => {
          if (s.number === data.current_step && !s.completed && !s.failed) {
            s.message = '正在执行...'
          }
        })
      }
      
      // 用results更新已完成的步骤状态
      if (data.results) {
        data.results.forEach(r => {
          const s = steps.value.find(s => s.number === r.step)
          if (s) {
            s.completed = r.success
            s.failed = !r.success
            s.message = r.message
            s.sql = r.sql || ''
            s.error = r.error || ''
            s.startTime = r.start_time || s.startTime
            s.elapsed = r.elapsed || s.elapsed
          }
        })
      }
      // 处理待确认操作
      if (data.pending_confirmation && !confirmDialog.value.visible) {
        confirmDialog.value = {
          visible: true,
          message: data.pending_confirmation.message,
          options: data.pending_confirmation.options,
          deployId: data.pending_confirmation.deploy_id
        }
      }
      // 用logs更新日志
      if (data.logs && data.logs.length > logs.value.length) {
        for (let i = logs.value.length; i < data.logs.length; i++) {
          const l = data.logs[i]
          if (l.type === 'step_complete') {
            logs.value.push({ time: new Date().toLocaleTimeString(), ok: l.success, msg: `[步骤${l.step}] ${l.name}: ${l.message}` })
          }
        }
      }
      // 部署完成
      if ((data.status === 'completed' || data.status === 'failed') && !doneMessageShown.value) {
        doneMessageShown.value = true  // 先设置标记，防止重复
        done.value = true; deploying.value = false
        clearInterval(pollTimer); pollTimer = null
        // 检查是否有关键步骤失败
        const criticalFailed = data.results && data.results.some(r => !r.success && [3, 4, 5, 6].includes(r.step))
        if (criticalFailed) {
          ElMessage.error('部署失败')
        } else if (data.status === 'completed') {
          ElMessage.success('部署完成')
        } else {
          ElMessage.warning('部署完成（部分步骤有警告）')
        }
      }
    } catch (e) { /* ignore */ }
  }, 1000)
}

const connectWS = (id) => {
  try {
    ws = new WebSocket(`ws://${window.location.host}/ws/${id}`)
    ws.onopen = () => {
      // WebSocket连上后停止轮询
      if (pollTimer) { clearInterval(pollTimer); pollTimer = null }
    }
    ws.onmessage = (ev) => {
      const d = JSON.parse(ev.data)
      if (d.type === 'step_complete') {
        const s = steps.value.find(s => s.number === d.step)
        if (s) { s.completed = d.success; s.failed = !d.success; s.message = d.message; s.sql = d.sql || ''; s.error = d.error || ''; s.startTime = d.start_time || s.startTime; s.elapsed = d.elapsed || s.elapsed; currentDeployStep.value = d.step }
        // 避免重复日志
        const logMsg = `[步骤${d.step}] ${d.name}: ${d.message}`
        if (!logs.value.some(l => l.msg === logMsg)) {
          logs.value.push({ time: new Date().toLocaleTimeString(), ok: d.success, msg: logMsg })
        }
        // 只有关键步骤失败才显示错误提示
        if (!d.success && [3, 4, 5, 6].includes(d.step)) {
          if (d.message && d.message.includes('ORA-12953')) {
            // 数据库大小超限，显示详细引导
            ElMessageBox.alert(
              '<div><p><strong>错误原因：</strong>Oracle 11g XE 数据库大小限制为 11GB，当前已超出限制。</p><p><strong>解决方案：</strong></p><ol><li>在"全局配置"中减小表空间大小（建议初始50MB，最大1GB）</li><li>删除不再使用的旧表空间和用户</li><li>联系管理员扩展数据库容量</li></ol><p><strong>当前数据库状态：</strong></p><p>可以在"环境检测"页面查看数据库空间使用情况</p></div>',
              '数据库空间不足',
              { dangerouslyUseHTMLString: true, confirmButtonText: '我知道了', type: 'warning' }
            )
          } else {
            ElMessage.error(`步骤${d.step} ${d.name}失败: ${d.message}`)
          }
        }
      }
      if (d.type === 'confirmation_needed') {
        // 显示确认对话框
        confirmDialog.value = {
          visible: true,
          message: d.message,
          options: d.options,
          deployId: d.deploy_id
        }
      }
      if (d.type === 'deploy_complete' && !doneMessageShown.value) {
        doneMessageShown.value = true
        done.value = true; deploying.value = false
        if (pollTimer) { clearInterval(pollTimer); pollTimer = null }
        // 不在这里显示消息，由轮询统一处理
      }
    }
    ws.onerror = () => { /* WebSocket失败，轮询兜底 */ }
    ws.onclose = () => { /* 连接关闭 */ }
  } catch (e) { /* WebSocket不可用，轮询兜底 */ }
}

const nextStep = () => currentStep.value++
const prevStep = () => currentStep.value--

// 处理确认操作
const handleConfirm = async (action) => {
  const deployId = confirmDialog.value.deployId
  confirmDialog.value.visible = false
  
  try {
    await axios.post(`/api/deploy/confirm/${deployId}?action=${action}`)
    ElMessage.info(action === 'overwrite' ? '继续覆盖导入...' : '跳过导入步骤...')
  } catch (e) {
    ElMessage.error('确认失败: ' + (e.response?.data?.detail || e.message))
  }
}

// 下载部署报告
let currentDeployId = ref('')
const downloadReport = () => {
  if (!currentDeployId.value) {
    ElMessage.warning('没有可下载的部署报告')
    return
  }
  // 在新标签页打开HTML报告，用户可以打印/保存为PDF
  window.open(`/api/deploy/report/${currentDeployId.value}`, '_blank')
}

const resetAll = () => {
  currentStep.value = 0; deploying.value = false; done.value = false; connResult.value = null
  steps.value.forEach(s => { s.completed = false; s.failed = false; s.message = ''; s.sql = ''; s.error = ''; s.startTime = ''; s.elapsed = '' })
  if (pollTimer) { clearInterval(pollTimer); pollTimer = null }
}

onUnmounted(() => { if (ws) ws.close(); if (pollTimer) clearInterval(pollTimer) })
</script>

<style scoped>
.deploy-container { max-width: 1000px; margin: 0 auto; }
.step-content { margin-top: 30px; }
.step-panel { min-height: 400px; }
.card-header { display: flex; justify-content: space-between; align-items: center; }
.step-actions { margin-top: 30px; display: flex; justify-content: center; gap: 20px; }
.form-tip { font-size: 12px; color: #999; margin-top: 2px; }
.deploy-steps { margin-top: 20px; }
.deploy-step-item { display: flex; align-items: center; padding: 12px; border-bottom: 1px solid #eee; }
.deploy-step-item.active { background: #e6f7ff; }
.deploy-step-item.completed { background: #f6ffed; }
.deploy-step-item.failed { background: #fff2f0; }
.step-number { width: 30px; height: 30px; border-radius: 50%; background: #d9d9d9; display: flex; align-items: center; justify-content: center; font-weight: bold; margin-right: 15px; }
.deploy-step-item.active .step-number { background: #1890ff; color: #fff; }
.deploy-step-item.completed .step-number { background: #52c41a; color: #fff; }
.deploy-step-item.failed .step-number { background: #ff4d4f; color: #fff; }
.step-info { flex: 1; }
.step-name { font-weight: 500; }
.step-message { font-size: 12px; color: #666; margin-top: 4px; }
.step-time { font-size: 11px; color: #999; margin-top: 2px; }
.summary-item { padding: 4px 0; font-size: 13px; display: flex; align-items: center; }
.step-status .success { color: #52c41a; font-size: 20px; }
.step-status .failed { color: #ff4d4f; font-size: 20px; }
.step-status .loading { color: #1890ff; font-size: 20px; animation: spin 1s linear infinite; }
@keyframes spin { from{transform:rotate(0deg)}to{transform:rotate(360deg)} }
.log-container { max-height: 300px; overflow-y: auto; background: #f5f5f5; padding: 10px; border-radius: 4px; }
.log-item { margin-bottom: 5px; font-family: monospace; font-size: 12px; }
.log-time { color: #999; margin-right: 10px; }
.log-msg.success { color: #52c41a; }
.log-msg.error { color: #ff4d4f; }
.step-sql-detail { margin-left: 45px; margin-bottom: 8px; }
.sql-block { background: #f8f8f8; padding: 10px; border-radius: 4px; font-size: 12px; font-family: monospace; white-space: pre-wrap; word-break: break-all; max-height: 300px; overflow-y: auto; margin: 0; }
.error-block { margin-top: 8px; }
.error-title { color: #ff4d4f; font-weight: bold; font-size: 13px; margin-bottom: 4px; }
.error-text { background: #fff2f0; border: 1px solid #ffccc7; padding: 10px; border-radius: 4px; font-size: 12px; font-family: monospace; white-space: pre-wrap; word-break: break-all; max-height: 200px; overflow-y: auto; margin: 0; color: #cf1322; }
</style>
