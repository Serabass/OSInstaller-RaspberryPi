import { useState, useEffect, useCallback, useRef } from 'react'
import {
  Layout,
  Card,
  Typography,
  Input,
  Select,
  Button,
  Progress,
  List,
  Space,
  message,
  Alert,
  Radio,
  InputNumber,
  Tabs,
} from 'antd'
import { DownloadOutlined, ExportOutlined, StopOutlined, FileTextOutlined, CloudServerOutlined, DeleteOutlined, CheckCircleOutlined } from '@ant-design/icons'

const { Header, Content } = Layout
const { Title, Text } = Typography

const api = (path, opts = {}) =>
  fetch(path, { headers: { Accept: 'application/json', ...opts.headers }, ...opts }).then((r) => r.json())

export default function App() {
  const [isos, setIsos] = useState([])
  const [profiles, setProfiles] = useState([])
  const [downloadProgress, setDownloadProgress] = useState(false)
  const [downloadPct, setDownloadPct] = useState(0)
  const [downloadStatusText, setDownloadStatusText] = useState('')
  const [downloading, setDownloading] = useState(false)
  const [isoUrl, setIsoUrl] = useState('')
  const [proxmoxVersion, setProxmoxVersion] = useState('9.1')
  const [ubuntuVersion, setUbuntuVersion] = useState('24.04')
  const [ubuntuIsoUrl, setUbuntuIsoUrl] = useState('')
  const [windowsIsoUrl, setWindowsIsoUrl] = useState('')
  const [fqdn, setFqdn] = useState('pve.local')
  const [rootPassword, setRootPassword] = useState('12345678')
  const [timezone, setTimezone] = useState('UTC')
  const [diskList, setDiskList] = useState('sda')
  const [tomlOut, setTomlOut] = useState('')
  const [tomlVisible, setTomlVisible] = useState(false)
  const [backingFile, setBackingFile] = useState('')
  const [gadgetDeviceName, setGadgetDeviceName] = useState('Proxmox Install')
  const [exportMsg, setExportMsg] = useState('')
  const [exportMsgType, setExportMsgType] = useState('info')
  const [gadgetStatus, setGadgetStatus] = useState(null)
  const [gadgetStatusLoading, setGadgetStatusLoading] = useState(false)
  const [recentIsoUrls, setRecentIsoUrls] = useState([])
  const [recentSettings, setRecentSettings] = useState([])
  const [answerSource, setAnswerSource] = useState('http')
  const [sshHost, setSshHost] = useState('192.168.88.3')
  const [sshUser, setSshUser] = useState('root')
  const [sshPassword, setSshPassword] = useState('')
  const [sshPort, setSshPort] = useState(22)
  const [sshKeyPath, setSshKeyPath] = useState('')
  const [remoteSourceIso, setRemoteSourceIso] = useState('')
  const [remoteOutputDir, setRemoteOutputDir] = useState('/tmp/out')
  const [rpiIp, setRpiIp] = useState('192.168.88.251')
  const [prepareViaSshLoading, setPrepareViaSshLoading] = useState(false)
  const [builderUrl, setBuilderUrl] = useState('http://192.168.88.3:8081')
  const [fetchIsoFromBuilderLoading, setFetchIsoFromBuilderLoading] = useState(false)
  const [builderProgressSteps, setBuilderProgressSteps] = useState([])
  const appliedInitialPreset = useRef(false)
  const lastDownloadUrlRef = useRef('')

  const loadIsos = useCallback(async () => {
    try {
      const list = await api('/api/isos')
      setIsos(list)
      if (list.length && !backingFile) setBackingFile(list[0].path)
    } catch (e) {
      console.error(e)
    }
  }, [backingFile])

  const loadProfiles = useCallback(async () => {
    try {
      const list = await api('/api/profiles')
      setProfiles(list)
    } catch (_) {}
  }, [])

  const loadPreferences = useCallback(async () => {
    try {
      const p = await api('/api/preferences')
      setRecentIsoUrls(p.recent_iso_urls || [])
      setRecentSettings(p.recent_settings || [])
    } catch (_) {}
  }, [])

  useEffect(() => {
    loadIsos()
    loadProfiles()
    loadPreferences()
  }, [loadIsos, loadProfiles, loadPreferences])

  useEffect(() => {
    if (recentIsoUrls.length && !isoUrl) setIsoUrl(recentIsoUrls[0])
  }, [recentIsoUrls])
  useEffect(() => {
    if (appliedInitialPreset.current || !recentSettings.length) return
    appliedInitialPreset.current = true
    const first = recentSettings[0]
    setFqdn(first.fqdn ?? 'pve.local')
    setTimezone(first.timezone ?? 'UTC')
    setDiskList(first.disk_list ?? 'sda')
    if (first.proxmox_version) setProxmoxVersion(first.proxmox_version)
    if (first.root_password !== undefined) setRootPassword(first.root_password ?? '')
  }, [recentSettings])

  const pollDownloadStatus = useCallback(
    (jobId) => {
      const proto = globalThis.location?.protocol === 'https:' ? 'wss:' : 'ws:'
      const host = globalThis.location?.host ?? ''
      const wsUrl = `${proto}//${host}/api/isos/download/ws/${jobId}`
      const ws = new WebSocket(wsUrl)
      ws.onmessage = (ev) => {
        try {
          const s = JSON.parse(ev.data)
          setDownloadPct(s.progress_pct ?? 0)
          setDownloadProgress(true)
          setDownloadStatusText(s.status === 'verifying' ? 'Verifying SHA256...' : 'Downloading...')
          if (s.status === 'done') {
            setDownloadProgress(false)
            setDownloadStatusText('')
            message.success(s.name ? `Ready: ${s.name}` : 'Downloaded')
            setDownloading(false)
            ws.close()
            loadIsos()
            const urlToSave = lastDownloadUrlRef.current
            if (urlToSave) {
              api('/api/preferences', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ add_iso_url: urlToSave }) }).then(() => loadPreferences()).catch(() => {})
            }
          } else if (s.status === 'error') {
            setDownloadProgress(false)
            setDownloadStatusText('')
            message.error('Error: ' + (s.error || ''))
            setDownloading(false)
            ws.close()
          }
        } catch (_) {}
      }
      ws.onerror = () => {
        message.error('WebSocket error')
        setDownloadProgress(false)
        setDownloadStatusText('')
        setDownloading(false)
      }
      ws.onclose = () => {}
    },
    [loadIsos, loadPreferences]
  )

  const handleDownloadUrl = async () => {
    const url = isoUrl.trim()
    if (!url) {
      message.warning('Enter URL.')
      return
    }
    lastDownloadUrlRef.current = url
    setDownloading(true)
    try {
      const res = await api('/api/isos/download', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url }),
      })
      pollDownloadStatus(res.job_id)
    } catch (e) {
      message.error(e.detail || e.message || 'Failed')
      setDownloading(false)
    }
  }

  const handleDownloadProxmox = async () => {
    setDownloading(true)
    try {
      const res = await api('/api/isos/download', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ proxmox_version: proxmoxVersion }),
      })
      pollDownloadStatus(res.job_id)
    } catch (e) {
      message.error(e.detail || e.message || 'Failed')
      setDownloading(false)
    }
  }

  const handleDownloadUbuntu = async () => {
    const pointRelease = { '24.04': '24.04.1', '22.04': '22.04.3' }[ubuntuVersion] || ubuntuVersion
    const url = `https://releases.ubuntu.com/${ubuntuVersion}/ubuntu-${pointRelease}-live-server-amd64.iso`
    lastDownloadUrlRef.current = url
    setDownloading(true)
    try {
      const res = await api('/api/isos/download', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url }),
      })
      pollDownloadStatus(res.job_id)
    } catch (e) {
      message.error(e.detail || e.message || 'Failed')
      setDownloading(false)
    }
  }

  const handleDownloadUbuntuUrl = async () => {
    const url = ubuntuIsoUrl.trim()
    if (!url) {
      message.warning('Enter URL.')
      return
    }
    lastDownloadUrlRef.current = url
    setDownloading(true)
    try {
      const res = await api('/api/isos/download', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url }),
      })
      pollDownloadStatus(res.job_id)
    } catch (e) {
      message.error(e.detail || e.message || 'Failed')
      setDownloading(false)
    }
  }

  const handleDownloadWindowsUrl = async () => {
    const url = windowsIsoUrl.trim()
    if (!url) {
      message.warning('Enter URL.')
      return
    }
    lastDownloadUrlRef.current = url
    setDownloading(true)
    try {
      const res = await api('/api/isos/download', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url }),
      })
      pollDownloadStatus(res.job_id)
    } catch (e) {
      message.error(e.detail || e.message || 'Failed')
      setDownloading(false)
    }
  }

  const handleGenerate = async () => {
    const params = {
      fqdn,
      timezone,
      disk_list: diskList.split(',').map((s) => s.trim()).filter(Boolean),
    }
    if (rootPassword) params.root_password = rootPassword
    try {
      const res = await api('/api/generate-answer', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(params),
      })
      setTomlOut(res.toml || '')
      setTomlVisible(true)
      api('/api/preferences', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          add_settings: { fqdn, timezone, disk_list: diskList, root_password: rootPassword, proxmox_version: proxmoxVersion },
        }),
      }).then(() => loadPreferences()).catch(() => {})
    } catch (e) {
      setTomlOut('Error: ' + e.message)
      setTomlVisible(true)
    }
  }

  const handleExportStart = async () => {
    const path = backingFile.trim()
    if (!path) {
      setExportMsg('Enter backing file path.')
      setExportMsgType('error')
      return
    }
    const params = new URLSearchParams({ backing_file: path })
    if (gadgetDeviceName.trim()) params.set('product', gadgetDeviceName.trim())
    try {
      const res = await api('/api/export/start?' + params.toString(), {
        method: 'POST',
      })
      if (res.detail) {
        setExportMsg(res.detail)
        setExportMsgType('error')
        return
      }
      setExportMsg(res.message || 'Started.')
      setExportMsgType('success')
    } catch (e) {
      setExportMsg(e.detail || e.message || 'Failed')
      setExportMsgType('error')
    }
  }

  const handleExportStop = async () => {
    try {
      const res = await api('/api/export/stop', { method: 'POST' })
      if (res.detail) {
        setExportMsg(res.detail)
        setExportMsgType('error')
        return
      }
      setExportMsg(res.message || 'Stopped.')
      setExportMsgType('success')
    } catch (e) {
      setExportMsg(e.detail || e.message || 'Failed')
      setExportMsgType('error')
    }
  }

  const handleGadgetStatus = async () => {
    setGadgetStatusLoading(true)
    setGadgetStatus(null)
    try {
      const res = await api('/api/export/gadget-status')
      setGadgetStatus(res)
      setExportMsg('')
    } catch (e) {
      setGadgetStatus({ error: e.detail || e.message || 'Failed' })
    } finally {
      setGadgetStatusLoading(false)
    }
  }

  const handlePrepareViaSsh = async () => {
    if (!sshHost.trim() || !sshUser.trim()) {
      message.warning('SSH host and user required.')
      return
    }
    if (!remoteSourceIso.trim() || !remoteOutputDir.trim()) {
      message.warning('Remote source ISO path and output dir required.')
      return
    }
    setPrepareViaSshLoading(true)
    try {
      const params = { fqdn, timezone, disk_list: diskList.split(',').map((s) => s.trim()).filter(Boolean) }
      if (rootPassword) params.root_password = rootPassword
      const genRes = await api('/api/generate-answer', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(params),
      })
      const answerToml = genRes.toml || ''
      if (answerSource === 'http') {
        const url = rpiIp.trim() ? `http://${rpiIp.trim()}/proxmox/answer.toml` : `${window.location.origin}/proxmox/answer.toml`
        if (!url.startsWith('http')) {
          message.warning('Set RPi IP for HTTP answer URL.')
          setPrepareViaSshLoading(false)
          return
        }
      }
      const answerHttpUrl = answerSource === 'http' ? (rpiIp.trim() ? `http://${rpiIp.trim()}/proxmox/answer.toml` : `${window.location.origin}/proxmox/answer.toml`) : undefined
      const r = await fetch('/api/prepare-iso-via-ssh', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({
          ssh_host: sshHost.trim(),
          ssh_user: sshUser.trim(),
          ssh_password: sshPassword || undefined,
          ssh_port: Number(sshPort) || 22,
          ssh_key_path: sshKeyPath.trim() || undefined,
          remote_source_iso: remoteSourceIso.trim(),
          remote_output_dir: remoteOutputDir.trim(),
          answer_source: answerSource,
          answer_http_url: answerHttpUrl,
          answer_toml: answerSource === 'baked' ? answerToml : undefined,
        }),
      })
      const data = await r.json()
      if (!r.ok) {
        message.error(data.detail || 'Prepare via SSH failed')
        return
      }
      message.success(data.message || 'ISO prepared on remote host.')
    } catch (e) {
      message.error(e.message || e.detail || 'Failed')
    } finally {
      setPrepareViaSshLoading(false)
    }
  }

  const handleFetchIsoFromBuilder = async () => {
    const url = (builderUrl || '').trim()
    if (!url) {
      message.warning('Enter builder server URL (e.g. http://192.168.1.50:8081).')
      return
    }
    setFetchIsoFromBuilderLoading(true)
    setBuilderProgressSteps([])
    try {
      const params = { fqdn, timezone, disk_list: diskList.split(',').map((s) => s.trim()).filter(Boolean) }
      if (rootPassword) params.root_password = rootPassword
      await api('/api/generate-answer', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(params),
      })
      const r = await fetch('/api/fetch-iso-from-builder', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({
          builder_url: url,
          proxmox_version: proxmoxVersion,
          raspberry_ip: (rpiIp || '').trim() || undefined,
          fqdn,
          root_password: rootPassword || undefined,
          timezone,
          disk_list: diskList,
          country: 'us',
          keyboard: 'en-us',
        }),
      })
      const data = await r.json()
      if (!r.ok) {
        message.error(data.detail || 'Fetch ISO from builder failed')
        return
      }
      const { job_id, builder_ws_url, builder_http_url, proxmox_version: pv } = data
      if (!job_id || !builder_ws_url) {
        message.error('Builder did not return job_id / builder_ws_url')
        return
      }

      const ws = new WebSocket(builder_ws_url)
      ws.onmessage = (ev) => {
        try {
          const msg = JSON.parse(ev.data)
          setBuilderProgressSteps((prev) => [...prev, { step: msg.step, message: msg.message || msg.detail, status: msg.status }])
          if (msg.status === 'done') {
            setBuilderProgressSteps((prev) => [...prev, { message: 'Downloading ISO to device...' }])
            fetch('/api/fetch-iso-from-builder/result', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
              body: JSON.stringify({ job_id, builder_http_url, proxmox_version: pv || proxmoxVersion, fqdn }),
            })
              .then((res) => res.json())
              .then((result) => {
                if (result.ok) {
                  message.success(result.message || 'ISO saved.')
                  loadIsos()
                  if (result.path) setBackingFile(result.path)
                  api('/api/preferences', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                      add_settings: { fqdn, timezone, disk_list: diskList, root_password: rootPassword, proxmox_version: proxmoxVersion },
                    }),
                  }).then(() => loadPreferences()).catch(() => {})
                } else {
                  message.error(result.detail || 'Failed to save ISO')
                }
              })
              .catch((err) => message.error(err.message || 'Failed to save ISO'))
              .finally(() => {
                ws.close()
                setFetchIsoFromBuilderLoading(false)
              })
          } else if (msg.status === 'error') {
            message.error(msg.detail || 'Build failed')
            ws.close()
            setFetchIsoFromBuilderLoading(false)
          }
        } catch (_) {}
      }
      ws.onerror = () => {
        message.error('WebSocket connection to builder failed')
        setFetchIsoFromBuilderLoading(false)
      }
      ws.onclose = () => {
        if (fetchIsoFromBuilderLoading) setFetchIsoFromBuilderLoading(false)
      }
    } catch (e) {
      message.error(e.message || e.detail || 'Failed')
      setFetchIsoFromBuilderLoading(false)
    }
  }

  const handleDeleteIso = async (path) => {
    try {
      const r = await fetch('/api/isos', {
        method: 'DELETE',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({ path }),
      })
      const data = await r.json().catch(() => ({}))
      if (!r.ok) {
        message.error(data.detail || 'Delete failed')
        return
      }
      message.success(data.message || 'ISO deleted')
      if (backingFile === path) setBackingFile('')
      loadIsos()
    } catch (e) {
      message.error(e.message || 'Delete failed')
    }
  }

  return (
    <Layout style={{ minHeight: '100vh' }}>
      <Header style={{ padding: '0 24px', background: '#001529' }}>
        <Title level={4} style={{ color: '#fff', margin: '16px 0', lineHeight: '32px' }}>
          Install Appliance
        </Title>
      </Header>
      <Content style={{ padding: 24, maxWidth: 720, margin: '0 auto', width: '100%' }}>
        <Text type="secondary" style={{ display: 'block', marginBottom: 24 }}>
          Prepare ISO and export to server via USB. Access: <code>http://&lt;rpi-ip&gt;:80</code>
        </Text>

        <Card title="ISOs" size="small" style={{ marginBottom: 16 }}>
          <Tabs
            defaultActiveKey="proxmox"
            items={[
              {
                key: 'proxmox',
                label: 'Proxmox VE',
                children: (
                  <Space direction="vertical" style={{ width: '100%' }} size="middle">
                    <Space wrap align="start">
                      <Input
                        style={{ width: 320 }}
                        placeholder="https://download.proxmox.com/iso/proxmox-ve_9.1-1.iso"
                        value={isoUrl}
                        onChange={(e) => setIsoUrl(e.target.value)}
                        onPressEnter={handleDownloadUrl}
                      />
                      <Button type="primary" icon={<DownloadOutlined />} onClick={handleDownloadUrl} loading={downloading}>
                        Download from URL
                      </Button>
                    </Space>
                    {recentIsoUrls.length > 0 && (
                      <Space align="center" wrap>
                        <Text type="secondary">Recent URLs:</Text>
                        <Select
                          placeholder="Pick a URL"
                          style={{ minWidth: 320 }}
                          options={recentIsoUrls.map((u) => ({ value: u, label: u.length > 56 ? u.slice(0, 53) + '...' : u }))}
                          onChange={(v) => setIsoUrl(v || '')}
                          allowClear
                        />
                      </Space>
                    )}
                    <Space wrap>
                      <Select
                        value={proxmoxVersion}
                        onChange={setProxmoxVersion}
                        options={[
                          { value: '9.1', label: '9.1' },
                          { value: '9.0', label: '9.0' },
                          { value: '8.4', label: '8.4' },
                          { value: '8.2', label: '8.2' },
                        ]}
                        style={{ width: 80 }}
                      />
                      <Button icon={<DownloadOutlined />} onClick={handleDownloadProxmox} loading={downloading}>
                        Download Proxmox ISO
                      </Button>
                    </Space>
                    {downloadProgress && (
                      <Space direction="vertical" size={0}>
                        {downloadStatusText && <Text type="secondary">{downloadStatusText}</Text>}
                        <Progress percent={downloadPct} status="active" style={{ maxWidth: 400 }} />
                      </Space>
                    )}
                    <List
                      size="small"
                      style={{ marginTop: 8 }}
                      dataSource={isos}
                      locale={{ emptyText: 'No ISO files. Download one above or add to data dir isos/.' }}
                      renderItem={(i) => (
                        <List.Item
                          actions={[
                            <Button
                              key="delete"
                              type="text"
                              danger
                              size="small"
                              icon={<DeleteOutlined />}
                              onClick={() => handleDeleteIso(i.path)}
                              aria-label="Delete ISO"
                            />,
                          ]}
                        >
                          {i.name} ({(i.size / 1024 / 1024).toFixed(1)} MiB)
                        </List.Item>
                      )}
                    />
                  </Space>
                ),
              },
              {
                key: 'ubuntu',
                label: 'Ubuntu',
                children: (
                  <Space direction="vertical" style={{ width: '100%' }} size="middle">
                    <Space wrap align="start">
                      <Input
                        style={{ width: 320 }}
                        placeholder="https://releases.ubuntu.com/24.04/ubuntu-24.04-live-server-amd64.iso"
                        value={ubuntuIsoUrl}
                        onChange={(e) => setUbuntuIsoUrl(e.target.value)}
                        onPressEnter={handleDownloadUbuntuUrl}
                      />
                      <Button
                        type="primary"
                        icon={<DownloadOutlined />}
                        loading={downloading}
                        onClick={handleDownloadUbuntuUrl}
                      >
                        Download from URL
                      </Button>
                    </Space>
                    <Space wrap>
                      <Select
                        value={ubuntuVersion}
                        onChange={setUbuntuVersion}
                        options={[
                          { value: '24.04', label: '24.04 LTS' },
                          { value: '22.04', label: '22.04 LTS' },
                        ]}
                        style={{ width: 120 }}
                      />
                      <Button icon={<DownloadOutlined />} onClick={handleDownloadUbuntu} loading={downloading}>
                        Download Ubuntu Server ISO
                      </Button>
                    </Space>
                    {downloadProgress && (
                      <Space direction="vertical" size={0}>
                        {downloadStatusText && <Text type="secondary">{downloadStatusText}</Text>}
                        <Progress percent={downloadPct} status="active" style={{ maxWidth: 400 }} />
                      </Space>
                    )}
                    <List
                      size="small"
                      style={{ marginTop: 8 }}
                      dataSource={isos}
                      locale={{ emptyText: 'No ISO files. Download one above or add to data dir isos/.' }}
                      renderItem={(i) => (
                        <List.Item
                          actions={[
                            <Button
                              key="delete"
                              type="text"
                              danger
                              size="small"
                              icon={<DeleteOutlined />}
                              onClick={() => handleDeleteIso(i.path)}
                              aria-label="Delete ISO"
                            />,
                          ]}
                        >
                          {i.name} ({(i.size / 1024 / 1024).toFixed(1)} MiB)
                        </List.Item>
                      )}
                    />
                  </Space>
                ),
              },
              {
                key: 'windows',
                label: 'Windows',
                children: (
                  <Space direction="vertical" style={{ width: '100%' }} size="middle">
                    <Alert
                      type="info"
                      showIcon
                      message="Official Windows ISOs"
                      description={
                        <>
                          Microsoft does not provide stable direct ISO links. Open the official page, choose edition and language, then copy the download link and paste below.
                          <Space style={{ marginTop: 8 }} wrap>
                            <a href="https://www.microsoft.com/software-download/windows11" target="_blank" rel="noopener noreferrer">Windows 11</a>
                            <a href="https://www.microsoft.com/software-download/windows10ISO" target="_blank" rel="noopener noreferrer">Windows 10</a>
                          </Space>
                        </>
                      }
                      style={{ marginBottom: 8 }}
                    />
                    <Space wrap align="start">
                      <Input
                        style={{ width: 360 }}
                        placeholder="Paste direct ISO URL from Microsoft download page"
                        value={windowsIsoUrl}
                        onChange={(e) => setWindowsIsoUrl(e.target.value)}
                        onPressEnter={handleDownloadWindowsUrl}
                      />
                      <Button
                        type="primary"
                        icon={<DownloadOutlined />}
                        loading={downloading}
                        onClick={handleDownloadWindowsUrl}
                      >
                        Download from URL
                      </Button>
                    </Space>
                    {downloadProgress && (
                      <Space direction="vertical" size={0}>
                        {downloadStatusText && <Text type="secondary">{downloadStatusText}</Text>}
                        <Progress percent={downloadPct} status="active" style={{ maxWidth: 400 }} />
                      </Space>
                    )}
                    <List
                      size="small"
                      style={{ marginTop: 8 }}
                      dataSource={isos}
                      locale={{ emptyText: 'No ISO files. Download one above or add to data dir isos/.' }}
                      renderItem={(i) => (
                        <List.Item
                          actions={[
                            <Button
                              key="delete"
                              type="text"
                              danger
                              size="small"
                              icon={<DeleteOutlined />}
                              onClick={() => handleDeleteIso(i.path)}
                              aria-label="Delete ISO"
                            />,
                          ]}
                        >
                          {i.name} ({(i.size / 1024 / 1024).toFixed(1)} MiB)
                        </List.Item>
                      )}
                    />
                  </Space>
                ),
              },
            ]}
          />
        </Card>

        <Card title="Profiles" size="small" style={{ marginBottom: 16 }}>
          <List
            size="small"
            dataSource={profiles}
            renderItem={(p) => <List.Item>{p.name || p.id}</List.Item>}
          />
        </Card>

        <Card title="Proxmox params (answer.toml)" size="small" style={{ marginBottom: 16 }}>
          <Space direction="vertical" style={{ width: '100%' }} size="small">
            {recentSettings.length > 0 && (
              <Space align="center" wrap>
                <Text type="secondary">Load preset:</Text>
                <Select
                  placeholder="Last used settings"
                  style={{ minWidth: 260 }}
                  options={recentSettings.map((s, i) => ({
                    value: i,
                    label: `${s.fqdn || 'pve.local'} / ${s.timezone || 'UTC'} / ${s.disk_list || 'sda'}`,
                  }))}
                  onChange={(idx) => {
                    const s = recentSettings[Number(idx)]
                    if (!s) return
                    setFqdn(s.fqdn ?? 'pve.local')
                    setTimezone(s.timezone ?? 'UTC')
                    setDiskList(s.disk_list ?? 'sda')
                    if (s.proxmox_version) setProxmoxVersion(s.proxmox_version)
                    setRootPassword(s.root_password ?? '')
                  }}
                  allowClear
                />
              </Space>
            )}
            <Space wrap>
              <Input addonBefore="FQDN" value={fqdn} onChange={(e) => setFqdn(e.target.value)} style={{ width: 200 }} />
              <Input.Password
                placeholder="Root password (optional)"
                value={rootPassword}
                onChange={(e) => setRootPassword(e.target.value)}
                style={{ width: 180 }}
              />
              <Input addonBefore="TZ" value={timezone} onChange={(e) => setTimezone(e.target.value)} style={{ width: 140 }} />
              <Input addonBefore="Disks" value={diskList} onChange={(e) => setDiskList(e.target.value)} style={{ width: 160 }} />
            </Space>
            <Space wrap>
              <Button type="primary" icon={<FileTextOutlined />} onClick={handleGenerate}>
                Generate answer.toml
              </Button>
              <Text type="secondary" style={{ fontSize: 12 }}>
                To build autoinstall ISO use &quot;Prepare ISO via builder server&quot; (Windows PC) below.
              </Text>
            </Space>
            {tomlVisible && (
              <pre style={{ background: '#f5f5f5', padding: 12, borderRadius: 6, overflow: 'auto', fontSize: 12 }}>
                {tomlOut}
              </pre>
            )}
            <Text type="secondary" style={{ fontSize: 12 }}>
              Answer via HTTP (answer is served from this device): <code>{typeof window !== 'undefined' ? `${window.location.origin}/proxmox/answer.toml` : '/proxmox/answer.toml'}</code> — use with prepare-iso <code>--fetch-from http --url "http://&lt;rpi-ip&gt;/proxmox/answer.toml"</code>
            </Text>
          </Space>
        </Card>

        <Card title="Prepare ISO via builder server" size="small" style={{ marginBottom: 16 }}>
          <Space direction="vertical" style={{ width: '100%' }} size="small">
            <Text type="secondary" style={{ fontSize: 12 }}>
              Builder (on PC) builds ISO with <code>--fetch-from http --url &quot;http://&lt;this device&gt;/proxmox/answer.toml&quot;</code> — answer is always pulled from this Raspberry. Then we download the ISO here. Fill Proxmox params above and Generate answer.toml first (or we do it in one click).
            </Text>
            <Space wrap align="center">
              <Input
                addonBefore="Builder URL"
                placeholder="http://192.168.88.3:8081"
                value={builderUrl}
                onChange={(e) => setBuilderUrl(e.target.value)}
                style={{ width: 320 }}
              />
              <Text type="secondary">Proxmox {proxmoxVersion}</Text>
              <Button
                type="primary"
                icon={<CloudServerOutlined />}
                onClick={handleFetchIsoFromBuilder}
                loading={fetchIsoFromBuilderLoading}
              >
                Prepare ISO via server
              </Button>
            </Space>
            {builderProgressSteps.length > 0 && (
              <Space direction="vertical" size={0} style={{ width: '100%', marginTop: 8 }}>
                <Text type="secondary" style={{ fontSize: 12 }}>Build progress:</Text>
                <List
                  size="small"
                  dataSource={builderProgressSteps}
                  renderItem={(item, idx) => (
                    <List.Item key={idx} style={{ padding: '2px 0' }}>
                      <Text style={{ fontSize: 12 }}>{item.message || item.step || (item.status === 'done' ? 'Done' : item.status === 'error' ? item.detail : '')}</Text>
                    </List.Item>
                  )}
                  style={{ maxHeight: 200, overflow: 'auto' }}
                />
              </Space>
            )}
          </Space>
        </Card>

        <Card title="Prepare ISO via SSH" size="small" style={{ marginBottom: 16 }}>
          <Space direction="vertical" style={{ width: '100%' }} size="small">
            <Space align="start">
              <Text type="secondary">Answer source:</Text>
              <Radio.Group
                options={[
                  { value: 'http', label: 'HTTP (installer fetches answer from this device)' },
                  { value: 'baked', label: 'Baked (embed answer from form into ISO)' },
                ]}
                value={answerSource}
                onChange={(e) => setAnswerSource(e.target.value)}
              />
            </Space>
            {answerSource === 'http' && (
              <Space align="center" wrap>
                <Text type="secondary">Answer URL (RPi IP):</Text>
                <Input
                  placeholder={typeof window !== 'undefined' ? window.location.hostname : '192.168.88.251'}
                  value={rpiIp}
                  onChange={(e) => setRpiIp(e.target.value)}
                  style={{ width: 160 }}
                />
                <Text type="secondary" style={{ fontSize: 12 }}>
                  → {rpiIp.trim() ? `http://${rpiIp.trim()}/proxmox/answer.toml` : (typeof window !== 'undefined' ? `${window.location.origin}/proxmox/answer.toml` : 'http://<rpi-ip>/proxmox/answer.toml')}
                </Text>
              </Space>
            )}
            <Space wrap align="start">
              <Input addonBefore="SSH host" value={sshHost} onChange={(e) => setSshHost(e.target.value)} placeholder="192.168.88.3" style={{ width: 180 }} />
              <Input addonBefore="user" value={sshUser} onChange={(e) => setSshUser(e.target.value)} placeholder="admin" style={{ width: 120 }} />
              <Input.Password addonBefore="password" value={sshPassword} onChange={(e) => setSshPassword(e.target.value)} placeholder="optional if key" style={{ width: 140 }} />
              <InputNumber addonBefore="port" min={1} max={65535} value={sshPort} onChange={(v) => setSshPort(v ?? 22)} style={{ width: 90 }} />
              <Input addonBefore="key path" value={sshKeyPath} onChange={(e) => setSshKeyPath(e.target.value)} placeholder="/home/user/.ssh/id_rsa" style={{ width: 220 }} />
            </Space>
            <Space wrap align="start">
              <Input
                addonBefore="Remote source ISO"
                value={remoteSourceIso}
                onChange={(e) => setRemoteSourceIso(e.target.value)}
                placeholder="Linux: /path/to/proxmox.iso; WSL: /home/user/isos/proxmox.iso"
                style={{ width: 420 }}
              />
              <Input
                addonBefore="Remote output dir"
                value={remoteOutputDir}
                onChange={(e) => setRemoteOutputDir(e.target.value)}
                placeholder="Linux: /tmp/out; WSL: /home/user/out"
                style={{ width: 240 }}
              />
            </Space>
            <Button type="primary" icon={<CloudServerOutlined />} onClick={handlePrepareViaSsh} loading={prepareViaSshLoading}>
              Prepare ISO on remote host
            </Button>
          </Space>
        </Card>

        <Card title="Export" size="small">
          <Space direction="vertical" style={{ width: '100%' }} size="small">
            <Alert
              type="info"
              showIcon
              message="Autoinstall (unattended)"
              description="The raw Proxmox ISO has no answer.toml inside. For unattended install: prepare an ISO with answer.toml on a PC (e.g. WSL/Debian) using proxmox-auto-install-assistant prepare-iso, copy the *-autoinstall.iso to this device (e.g. into isos/), then select that ISO below and Start gadget. See README / docs."
              style={{ marginBottom: 8 }}
            />
            <Space align="center" wrap>
              <Text>ISO:</Text>
              <Select
                placeholder="Choose downloaded ISO"
                value={backingFile && isos.some((i) => i.path === backingFile) ? backingFile : undefined}
                onChange={setBackingFile}
                options={isos.map((i) => ({
                  value: i.path,
                  label: `${i.name} (${(i.size / 1024 / 1024).toFixed(1)} MiB)`,
                }))}
                style={{ minWidth: 320 }}
                allowClear
              />
            </Space>
            <Input
              placeholder="Or enter path: /data/isos/proxmox-ve_9.1-1.iso"
              value={backingFile}
              onChange={(e) => setBackingFile(e.target.value)}
              style={{ maxWidth: 480 }}
            />
            <Space align="center" wrap>
              <Text type="secondary">Device name (BIOS):</Text>
              <Input
                placeholder="e.g. Proxmox Install"
                value={gadgetDeviceName}
                onChange={(e) => setGadgetDeviceName(e.target.value)}
                style={{ width: 220 }}
                allowClear
              />
              <Text type="secondary" style={{ fontSize: 12 }}>Shown in boot menu; empty = &quot;Proxmox Install&quot;</Text>
            </Space>
            <Space>
              <Button type="primary" icon={<ExportOutlined />} onClick={handleExportStart}>
                Start gadget (connect USB to server)
              </Button>
              <Button icon={<StopOutlined />} onClick={handleExportStop}>
                Stop gadget
              </Button>
              <Button icon={<CheckCircleOutlined />} onClick={handleGadgetStatus} loading={gadgetStatusLoading}>
                Check Gadget mode
              </Button>
            </Space>
            {exportMsg && (
              <Alert message={exportMsg} type={exportMsgType} showIcon style={{ marginTop: 8 }} />
            )}
            {gadgetStatus && !gadgetStatus.error && (
              <Alert
                type={gadgetStatus.gadget_active ? 'success' : gadgetStatus.configfs_ok && gadgetStatus.udc_ok ? 'info' : 'warning'}
                showIcon
                message="Gadget status"
                description={
                  <Space direction="vertical" size={0} style={{ fontSize: 12 }}>
                    <Text>configfs: {gadgetStatus.configfs_ok ? 'OK' : 'fail'}</Text>
                    <Text>UDC: {gadgetStatus.udc_ok ? (gadgetStatus.udc_name || 'OK') : 'fail'}</Text>
                    <Text>Gadget active: {gadgetStatus.gadget_active ? 'yes' : 'no'}</Text>
                    {gadgetStatus.backing_file && <Text>Backing file: {gadgetStatus.backing_file}</Text>}
                    {gadgetStatus.message && <Text type="secondary">{gadgetStatus.message}</Text>}
                  </Space>
                }
                style={{ marginTop: 8 }}
              />
            )}
            {gadgetStatus?.error && (
              <Alert message={gadgetStatus.error} type="error" showIcon style={{ marginTop: 8 }} />
            )}
          </Space>
        </Card>
      </Content>
    </Layout>
  )
}
