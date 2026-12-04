<script lang="ts">
	import ArrowIcon from '@lucide/svelte/icons/corner-down-right'
	import FAQIcon from '@lucide/svelte/icons/circle-question-mark'
	import HabitatIcon from '@lucide/svelte/icons/fish'
	import InventoryIcon from '@lucide/svelte/icons/ruler-dimension-line'
	import NetworkMethodsIcon from '@lucide/svelte/icons/waypoints'
	import ScoringIcon from '@lucide/svelte/icons/search-alert'
	import ChartIcon from '@lucide/svelte/icons/chart-no-axes-combined'

	import { resolve } from '$app/paths'

	const items = [
		{ id: 'faq', url: '/faq/', label: 'Frequently asked questions', icon: FAQIcon },
		{
			id: 'inventory',
			url: '/methods/inventory/',
			label: 'Barrier inventory methods',
			icon: InventoryIcon,
			children: [
				{
					id: 'estimated',
					url: '/methods/estimated-dams/',
					label: 'Estimated dam methods'
				}
			]
		},
		{
			id: 'network',
			url: '/methods/network/',
			label: 'Network analysis methods',
			icon: NetworkMethodsIcon,
			children: [
				{ id: 'length', url: '/methods/length/', label: 'Network length' },
				{ id: 'complexity', url: '/methods/complexity/', label: 'Network complexity' },
				{ id: 'unaltered', url: '/methods/unaltered/', label: 'Channel alteration' },
				{ id: 'landcover', url: '/methods/landcover', label: 'Floodplain natural landcover' }
			]
		},
		{
			id: 'species',
			label: 'Species & habitat analysis methods',
			icon: HabitatIcon,
			children: [
				{
					id: 'sgcn',
					url: '/methods/sgcn/',
					label: 'Listed species and Species of Greatest Conservation Need'
				},
				{
					id: 'species-habitat',
					url: '/methods/fish-habitat/',
					label: 'Fish species habitat'
				},
				{
					id: 'critical-habitat',
					url: '/methods/critical-habitat/',
					label: 'Critical habitat'
				},
				{
					id: 'modeled-fish-richness',
					url: '/methods/modeled-fish-richness/',
					label: 'Fish species richness'
				},
				{
					id: 'coldwater-habitat',
					url: '/methods/coldwater-habitat/',
					label: 'Coldwater habitat'
				}
			]
		},

		{
			id: 'scoring',
			url: '/methods/scoring/',
			label: 'How are barriers prioritized?',
			icon: ScoringIcon
		},
		{
			id: 'statistics',
			url: '/statistics',
			label: 'Aquatic barrier statistics',
			icon: ChartIcon
		}
	]
</script>

{#each items as item, i (item.id)}
	<div>
		{#if i > 0}
			<hr class="border-t-0 my-4 border-t-grey-2 sm:border-t" />
		{/if}
		<div class="flex gap-2 leading-normal">
			<item.icon class="size-5 text-muted-foreground flex-none" />
			{#if item.url}
				<a href={resolve(item.url)} class="block flex-auto">{item.label}</a>
			{:else}
				{item.label}
			{/if}
		</div>
		{#if item.children}
			<div class="mb-6 mt-1">
				{#each item.children as child (child.id)}
					<div class="flex gap-2 not-first:mt-2 ml-7 leading-normal">
						<ArrowIcon class="size-4 text-muted-foreground/50 flex-none" aria-hidden="true" />
						<a href={resolve(child.url)} class="block flex-auto">{child.label}</a>
					</div>
				{/each}
			</div>
		{/if}
	</div>
{/each}
