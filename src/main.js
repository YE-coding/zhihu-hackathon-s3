import data from "../claims.json";
import "./style.css";

const categories = {
  "college-independence": "大学生活",
  "first-job": "职业选择",
  rent: "日常生活",
  "long-distance": "人际关系",
  "learn-coding": "学习与技术",
  "pdf-device": "设备对比",
  skincare: "购物",
};

const questionList = document.querySelector("#question-list");
const questionSelect = document.querySelector("#question-select");
const title = document.querySelector("#question-title");
const category = document.querySelector("#question-category");
const scenarioPanel = document.querySelector("#rental-scenarios");
const reasonSection = document.querySelector("#reason-section");
const reasonList = document.querySelector("#reasons");
const reasonTemplate = document.querySelector("#reason-template");
const sourceSection = document.querySelector("#source-section");
const sourceList = document.querySelector("#question-sources");
const sortNote = document.querySelector("#sort-note");
const weekStops = [...document.querySelectorAll(".week-stops span")];

let questionId = "rent";
let scenarioId = "onsite-five-days";

function showQuestion(id) {
  questionId = id;
  questionSelect.value = id;
  for (const button of questionList.querySelectorAll("button")) {
    if (button.value === id) {
      button.setAttribute("aria-current", "true");
    } else {
      button.removeAttribute("aria-current");
    }
  }
  renderQuestion();
}

function appendQuestion(question) {
  const item = document.createElement("li");
  const button = document.createElement("button");
  button.type = "button";
  button.value = question.id;
  button.textContent = question.title;
  button.addEventListener("click", () => showQuestion(question.id));
  item.append(button);
  questionList.append(item);

  const option = document.createElement("option");
  option.value = question.id;
  option.textContent = question.title;
  questionSelect.append(option);
}

function renderQuestion() {
  const question = data.questions.find((item) => item.id === questionId);
  const rent = questionId === "rent";
  title.textContent = question.title;
  category.textContent = categories[questionId];
  scenarioPanel.hidden = !rent;
  reasonSection.hidden = !rent;
  sourceSection.hidden = rent;

  if (rent) {
    renderRent();
  } else {
    renderSources(question.source_urls);
  }
}

function renderSources(urls) {
  sourceList.replaceChildren();
  for (const [index, url] of urls.entries()) {
    const item = document.createElement("li");
    const link = document.createElement("a");
    link.href = url;
    link.textContent = urls.length > 1 ? "知乎来源 " + (index + 1) : "查看知乎原文";
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    item.append(link);
    sourceList.append(item);
  }
}

function matchesScenario(claim) {
  return claim.scenario_ids.includes(scenarioId);
}

function renderRent() {
  const fiveDays = scenarioId === "onsite-five-days";
  for (const [index, stop] of weekStops.entries()) {
    stop.classList.toggle("active-day", fiveDays || index < 2);
  }

  const claims = data.claims
    .filter((claim) => claim.question_id === questionId)
    .sort((left, right) => Number(matchesScenario(right)) - Number(matchesScenario(left)));

  sortNote.textContent = fiveDays ? "按每周到岗五天排序" : "按每周到岗两天排序";
  reasonList.replaceChildren();
  for (const claim of claims) {
    const card = reasonTemplate.content.cloneNode(true);
    const article = card.querySelector("article");
    const match = matchesScenario(claim);
    article.classList.toggle("is-matched", match);
    article.classList.toggle("is-home", claim.id === "rent-02");
    card.querySelector("h3").textContent = claim.stance;
    card.querySelector(".match-label").hidden = !match;
    card.querySelector(".reason-copy").textContent = claim.reason;
    card.querySelector(".condition dd").textContent = claim.condition;

    const link = card.querySelector(".source-link");
    link.href = claim.source_url;
    link.textContent = "知乎原文 · " + claim.source_locator;
    reasonList.append(card);
  }
}

for (const question of data.questions) appendQuestion(question);
questionSelect.addEventListener("change", () => showQuestion(questionSelect.value));
scenarioPanel.addEventListener("change", (event) => {
  scenarioId = event.target.value;
  renderRent();
});
showQuestion(questionId);
