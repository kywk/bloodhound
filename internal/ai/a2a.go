package ai

import (
	"encoding/json"
	"errors"
	"time"
)

// Decode the id separately so an unusable status or artifact can't prevent
// saving the handle returned by SendMessage.
type task struct {
	ID                string
	Status, Artifacts json.RawMessage
}

type part struct {
	Data json.RawMessage
	Text string
}

type artifact struct {
	Parts []part
}

func extract(parts []part) (json.RawMessage, error) {
	if len(parts) != 1 {
		return nil, errResult
	}
	p := parts[0]
	if p.Data != nil && p.Text == "" {
		return result(p.Data)
	}
	if p.Data == nil && p.Text != "" {
		return result(json.RawMessage(p.Text))
	}
	return nil, errResult
}

func (c *client) send(messageID string, packet json.RawMessage, saveTask func(string) error) (json.RawMessage, error) {
	body := map[string]any{
		"message": map[string]any{
			"role": "ROLE_USER", "messageId": messageID,
			"parts": []map[string]json.RawMessage{{"data": packet}},
		},
		"configuration": map[string]bool{"returnImmediately": true},
	}
	var reply struct {
		Task    *task
		Message json.RawMessage
	}
	_, err := c.request("/message:send", body, true, &reply)
	if err == nil && reply.Task == nil && reply.Message != nil {
		var m struct {
			Role  string
			Parts []part
		}
		if json.Unmarshal(reply.Message, &m) != nil || m.Role != "ROLE_AGENT" {
			return nil, errResult
		}
		return extract(m.Parts)
	}
	if err == nil && (reply.Task == nil || !segment.MatchString(reply.Task.ID)) {
		err = ErrUncertain
	}
	var id string
	if err != nil {
		if c.p.Mode != "corgi" || !errors.Is(err, ErrUncertain) || c.ctx.Err() != nil {
			return nil, err
		}
		id = c.lookup(messageID)
		if id == "" {
			return nil, err
		}
	} else {
		id = reply.Task.ID
	}
	if saveTask == nil || saveTask(id) != nil {
		return nil, errors.Join(ErrUncertain, errors.New("無法保存外部任務識別碼"))
	}
	if err == nil {
		if reply.Message != nil {
			return nil, errResult
		}
		if raw, done, err := reply.Task.outcome(true); done {
			return raw, err
		}
	}
	return c.poll(id)
}

func (c *client) poll(id string) (json.RawMessage, error) {
	// A recovered task is a summary only. Always GET its full, current state.
	for delay := 250 * time.Millisecond; ; {
		var current task
		if _, err := c.request("/tasks/"+id, nil, true, &current); err != nil {
			return nil, errors.Join(ErrUncertain, err)
		}
		if current.ID != id {
			return nil, errors.Join(ErrUncertain, errors.New("外部任務識別碼不符"))
		}
		if raw, done, err := current.outcome(false); done {
			return raw, err
		}
		select {
		case <-c.ctx.Done():
			return nil, errors.Join(ErrUncertain, c.ctx.Err())
		case <-time.After(delay):
			delay = min(delay*2, 3*time.Second)
		}
	}
}

func (t task) outcome(initial bool) (json.RawMessage, bool, error) {
	if initial && t.Status == nil {
		return nil, false, nil
	}
	var status struct{ State string }
	if json.Unmarshal(t.Status, &status) != nil {
		return nil, true, ErrUncertain
	}
	switch status.State {
	case "TASK_STATE_SUBMITTED", "TASK_STATE_WORKING":
		return nil, false, nil
	case "TASK_STATE_CANCELED":
		return nil, true, ErrCanceled
	case "TASK_STATE_REJECTED":
		return nil, true, ErrRejected
	case "TASK_STATE_FAILED":
		return nil, true, errors.New("外部任務失敗")
	case "TASK_STATE_AUTH_REQUIRED", "TASK_STATE_INPUT_REQUIRED":
		return nil, true, errors.New("外部任務需要額外授權或輸入")
	case "TASK_STATE_COMPLETED":
		var artifacts []artifact
		if initial && t.Artifacts == nil {
			return nil, false, nil
		}
		if json.Unmarshal(t.Artifacts, &artifacts) != nil || len(artifacts) != 1 {
			return nil, true, errResult
		}
		raw, err := extract(artifacts[0].Parts)
		return raw, true, err
	default:
		return nil, true, ErrUncertain
	}
}
